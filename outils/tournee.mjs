// Point d'entrée de la tâche quotidienne (voir .github/workflows/publier.yml).
import { execFileSync } from 'node:child_process';
import { existsSync, readFileSync, readdirSync, writeFileSync } from 'node:fs';
import { Refus, clientInstagram, jourMontreal, lotApprouve, publier, reelDuJour, verifierLot } from './publier.mjs';

const env = (n) => {
  const v = process.env[n]?.trim();
  if (!v) throw new Refus(`Réglage manquant : ${n}.`);
  return v;
};
const git = (...a) => execFileSync('git', a, { stdio: 'pipe' });

async function main() {
  if (existsSync('PAUSE')) return console.log('En pause : rien ne part.');
  const etat = JSON.parse(readFileSync('etat.json', 'utf8'));
  const lots = readdirSync('lots').filter((f) => f.endsWith('.json')).map((f) => {
    const octets = readFileSync(`lots/${f}`);
    return { chemin: `lots/${f}`, octets, lot: verifierLot(JSON.parse(octets)) };
  });
  const reel = reelDuJour(lots, jourMontreal(Date.now()), etat);
  if (!reel) return console.log("Aucun Reel à publier aujourd'hui.");

  const depot = env('GITHUB_REPOSITORY');
  const gh = async (c) => {
    const r = await fetch(`https://api.github.com/repos/${depot}${c}`, {
      headers: { authorization: `Bearer ${env('GITHUB_TOKEN')}`, accept: 'application/vnd.github+json' },
    });
    if (!r.ok) throw new Refus(`GitHub a refusé (${r.status}).`);
    return r.json();
  };
  if (!(await lotApprouve({ gh, chemin: reel.chemin, octets: reel.octetsLot, approbateur: env('APPROBATEUR') })))
    throw new Refus(`${reel.id} : ce lot n'a pas ton oui. Rien n'est publié.`);

  const lien = await publier({
    reel,
    ig: clientInstagram({ jeton: env('INSTAGRAM_JETON') }),
    compte: env('COMPTE'),
    adresseVideo: `${env('ADRESSE_PAGES').replace(/\/$/, '')}/${reel.video}`,
    lireVideoLocale: async (c) => readFileSync(c),
    lireVideoEnLigne: async (u) => {
      const r = await fetch(u);
      if (!r.ok) throw new Refus(`Vidéo introuvable en ligne (${r.status}).`);
      return Buffer.from(await r.arrayBuffer());
    },
    noter: async (id, v) => {
      etat[id] = { ...v, quand: new Date().toISOString() };
      writeFileSync('etat.json', `${JSON.stringify(etat, null, 2)}\n`);
      git('add', 'etat.json');
      git('commit', '-m', `${id} : ${v.etat}`);
      git('push');
    },
    attendre: (ms) => new Promise((f) => setTimeout(f, ms)),
  });
  console.log(`En ligne : ${lien}`);
}

main().catch((e) => {
  console.error(e instanceof Refus ? e.message : 'Erreur imprévue, rien de plus à dire ici.');
  process.exitCode = 1;
});
