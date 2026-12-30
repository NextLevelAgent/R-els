// Publie le Reel du jour sur Instagram, seulement s'il fait partie d'un lot
// approuvé par le propriétaire dans GitHub. Aucun secret ni statistique dans la sortie.
import { createHash } from 'node:crypto';

export const HOTE = 'https://graph.facebook.com/v26.0';
const FUSEAU = 'America/Montreal';

export class Refus extends Error {}

export const empreinte = (octets) => createHash('sha256').update(octets).digest('hex');

export const jourMontreal = (ms) =>
  new Intl.DateTimeFormat('en-CA', { timeZone: FUSEAU, year: 'numeric', month: '2-digit', day: '2-digit' }).format(ms);

/** Un lot mal formé ne publie rien. */
export function verifierLot(lot) {
  if (!Array.isArray(lot?.reels) || lot.reels.length === 0) throw new Refus('Lot vide ou illisible.');
  const vus = new Set();
  for (const r of lot.reels) {
    if (!/^[a-z0-9-]{3,60}$/.test(r.id ?? '') || vus.has(r.id)) throw new Refus('Identifiant absent, invalide ou en double.');
    vus.add(r.id);
    if (!/^\d{4}-\d{2}-\d{2}$/.test(r.date ?? '')) throw new Refus(`${r.id} : date invalide.`);
    if (!/^videos\/[a-z0-9-]+\.mp4$/.test(r.video ?? '')) throw new Refus(`${r.id} : chemin de vidéo invalide.`);
    if (!/^[0-9a-f]{64}$/.test(r.sha256 ?? '')) throw new Refus(`${r.id} : empreinte de la vidéo absente.`);
    if (typeof r.legende !== 'string' || !r.legende.trim() || r.legende.length > 2200) throw new Refus(`${r.id} : texte absent ou trop long.`);
    if (typeof r.etiquette_ia !== 'boolean') throw new Refus(`${r.id} : l'étiquette IA doit être vraie ou fausse, jamais oubliée.`);
  }
  return lot;
}

/** Jamais de rattrapage : un Reel dont la date est passée attend une nouvelle décision. */
export function reelDuJour(lots, jour, etat) {
  const dus = lots.flatMap((l) => l.lot.reels.map((r) => ({ ...r, chemin: l.chemin, octetsLot: l.octets }))).filter((r) => r.date === jour);
  if (dus.length > 1) throw new Refus('Deux Reels portent la date du jour.');
  const r = dus[0];
  if (!r) return null;
  const e = etat[r.id]?.etat;
  if (e === 'publie') return null;
  if (e) throw new Refus(`${r.id} : essai précédent interrompu. Vérifier sur Instagram avant de continuer.`);
  return r;
}

/**
 * Vrai seulement si l'approbateur a dit oui à CE contenu exact : le lot au commit
 * approuvé doit être identique, octet pour octet, au lot d'aujourd'hui.
 */
export async function lotApprouve({ gh, chemin, octets, approbateur }) {
  const runs = (await gh('/actions/workflows/approuver.yml/runs?status=success&event=workflow_dispatch&per_page=50')).workflow_runs ?? [];
  for (const run of runs) {
    const avis = await gh(`/actions/runs/${run.id}/approvals`);
    const oui = avis.some((a) => a.state === 'approved' && a.user?.login?.toLowerCase() === approbateur.toLowerCase() && a.environments?.some((e) => e.name?.toLowerCase() === 'approbation'));
    if (!oui) continue;
    const f = await gh(`/contents/${chemin}?ref=${run.head_sha}`).catch(() => null);
    if (f?.content && Buffer.from(f.content, 'base64').equals(octets)) return true;
  }
  return false;
}

export function clientInstagram({ jeton, fetch = globalThis.fetch }) {
  return async (methode, chemin, params = {}) => {
    const url = new URL(HOTE + chemin);
    const init = { method: methode, headers: { authorization: `Bearer ${jeton}` } };
    if (methode === 'GET') for (const [k, v] of Object.entries(params)) url.searchParams.set(k, v);
    else init.body = new URLSearchParams(params);
    const rep = await fetch(url, init);
    const corps = await rep.json().catch(() => ({}));
    // Le code suffit : le message de Meta peut répéter la requête.
    if (!rep.ok || corps.error) throw new Refus(`Instagram a refusé (${rep.status}, code ${corps.error?.code ?? 'inconnu'}${corps.error?.error_subcode ? `, détail ${corps.error.error_subcode}` : ''}).`);
    return corps;
  };
}

export async function publier({ reel, ig, compte, adresseVideo, lireVideoLocale, lireVideoEnLigne, noter, attendre }) {
  if (empreinte(await lireVideoLocale(reel.video)) !== reel.sha256) throw new Refus(`${reel.id} : la vidéo n'est plus celle qui a été approuvée.`);
  if (empreinte(await lireVideoEnLigne(adresseVideo)) !== reel.sha256) throw new Refus(`${reel.id} : la vidéo en ligne n'est pas celle qui a été approuvée.`);

  // Unified Login : la clé donne la liste des comptes qu'elle ouvre. Un seul est permis.
  const comptes = (await ig('GET', '/me/assigned_instagram_accounts')).data ?? [];
  if (comptes.length !== 1) throw new Refus(`La clé doit ouvrir un seul compte Instagram, elle en ouvre ${comptes.length}.`);
  const moi = await ig('GET', `/${comptes[0].id}`, { fields: 'username' });
  if (moi.username !== compte) throw new Refus("La clé n'ouvre pas le bon compte Instagram.");
  const idCompte = comptes[0].id;

  const boite = await ig('POST', `/${idCompte}/media`, {
    media_type: 'REELS',
    video_url: adresseVideo,
    caption: reel.legende,
    share_to_feed: 'true',
    is_ai_generated: String(reel.etiquette_ia),
  });
  let statut = 'IN_PROGRESS';
  for (let i = 0; i < 10 && statut === 'IN_PROGRESS'; i++) {
    await attendre(60_000);
    statut = (await ig('GET', `/${boite.id}`, { fields: 'status_code' })).status_code;
  }
  if (statut !== 'FINISHED') throw new Refus(`${reel.id} : Instagram n'a pas préparé la vidéo (${statut}).`);

  // Noté AVANT l'envoi : si la suite casse, le prochain passage s'arrête au lieu de publier deux fois.
  await noter(reel.id, { etat: 'en_cours' });
  const media = await ig('POST', `/${idCompte}/media_publish`, { creation_id: boite.id });
  await noter(reel.id, { etat: 'publie', media: media.id });

  const vu = await ig('GET', `/${media.id}`, { fields: 'permalink,is_ai_generated' });
  if (reel.etiquette_ia && vu.is_ai_generated !== true) throw new Refus(`${reel.id} : en ligne, mais SANS étiquette IA. À ajouter à la main dans Instagram.`);
  return vu.permalink;
}
