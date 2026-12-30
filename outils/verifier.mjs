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
