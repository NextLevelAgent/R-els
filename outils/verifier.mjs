// Vérifie la connexion par des lectures seulement : ce fichier ne publie jamais rien.
import { clientInstagram } from './publier.mjs';

const dire = (ok, texte) => {
  console.log(`::${ok ? 'notice' : 'error'}::${texte}`);
  if (!ok) process.exitCode = 1;
};
const { INSTAGRAM_JETON: jeton, COMPTE: compte, ADRESSE_PAGES: pages } = process.env;

try {
  const r = await fetch(`${pages}/etat.json`);
  dire(r.ok, `Pages : ${r.ok ? 'en ligne' : `absent (${r.status})`}`);
} catch {
  dire(false, 'Pages : injoignable');
}

if (!jeton?.trim()) dire(false, 'Clé : absente');
else {
  // La forme seulement, jamais la valeur.
  const j = jeton.trim();
  const type = j.startsWith('EAA') ? 'Facebook, le bon type' : j.startsWith('IG') ? 'Instagram Login, pas le bon type' : /^\d+\|/.test(j) ? "jeton d'appli, pas le bon type" : /^[0-9a-f]{32}$/.test(j) ? "clé secrète de l'appli, pas le bon type" : 'inconnu';
  dire(type.endsWith('le bon type') && !type.includes('pas'), `Forme de la clé : ${type}`);
  if (/[^A-Za-z0-9]/.test(j) && type.startsWith('Facebook')) dire(false, 'Forme de la clé : contient un caractère de trop (espace, point ou retour de ligne)');
  if (type.startsWith('Facebook') && j.length < 100) dire(false, 'Forme de la clé : trop courte, la copie est probablement coupée');
  const ig = clientInstagram({ jeton: jeton.trim() });
  let etape = 'Clé';
  try {
    const comptes = (await ig('GET', '/me/assigned_instagram_accounts')).data ?? [];
    dire(comptes.length === 1, `Clé : ouvre ${comptes.length} compte(s)`);
    if (comptes.length === 1) {
      etape = 'Compte';
      const { username } = await ig('GET', `/${comptes[0].id}`, { fields: 'username' });
      dire(username === compte, `Compte : ${username === compte ? 'le bon' : 'pas celui attendu'}`);
      etape = 'Droit de publier';
      await ig('GET', `/${comptes[0].id}/content_publishing_limit`, { fields: 'quota_usage' });
      dire(true, 'Droit de publier : reconnu');
    }
  } catch (e) {
    dire(false, `${etape} : ${e.constructor.name === 'Refus' ? e.message : 'erreur réseau'}`);
  }
}
