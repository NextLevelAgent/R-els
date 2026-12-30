import assert from 'node:assert/strict';
import { test } from 'node:test';
import { clientInstagram, empreinte, jourMontreal, lotApprouve, publier, reelDuJour, verifierLot } from './publier.mjs';

const video = Buffer.from('video');
const base = { id: 'toit-1', date: '2027-01-05', video: 'videos/toit-1.mp4', sha256: empreinte(video), legende: 'Texte. Démonstration.', etiquette_ia: true };
const octets = Buffer.from(JSON.stringify({ reels: [base] }));

function scene({ statuts = ['FINISHED'], username = 'nextlevelagent.ia', etiquetteVue = true, publieCasse = false, local = video, enLigne = video, comptes = [{ id: '9' }] } = {}) {
  const appels = [], notes = [];
  const ig = async (m, c, p) => {
    appels.push([m, c, p]);
    if (c === '/me/assigned_instagram_accounts') return { data: comptes };
    if (c === '/9') return { username };
    if (c === '/9/media') return { id: 'b1' };
    if (c === '/b1') return { status_code: statuts.length > 1 ? statuts.shift() : statuts[0] };
    if (c === '/9/media_publish') { if (publieCasse) throw new Error('coupure'); return { id: 'm1' }; }
    if (c === '/m1') return { permalink: 'https://instagram.com/reel/x', is_ai_generated: etiquetteVue };
    throw new Error(c);
  };
  const lancer = (reel = base) => publier({ reel, ig, compte: 'nextlevelagent.ia', adresseVideo: 'https://x/v.mp4',
    lireVideoLocale: async () => local, lireVideoEnLigne: async () => enLigne, noter: async (id, v) => notes.push(v.etat), attendre: async () => {} });
  const sorti = () => appels.some(([, c]) => c === '/9/media_publish');
  return { lancer, appels, notes, sorti };
}

test('publie, avec étiquette à la création, et note avant puis après', async () => {
  const s = scene({ statuts: ['IN_PROGRESS', 'FINISHED'] });
  assert.equal(await s.lancer(), 'https://instagram.com/reel/x');
  assert.equal(s.appels.find(([, c]) => c === '/9/media')[2].is_ai_generated, 'true');
  assert.deepEqual(s.notes, ['en_cours', 'publie']);
});
test('vidéo changée après le oui, ici ou en ligne : rien ne part', async () => {
  for (const o of [{ local: Buffer.from('autre') }, { enLigne: Buffer.from('autre') }]) {
    const s = scene(o);
    await assert.rejects(s.lancer(), /approuvée/);
    assert.equal(s.appels.length, 0);
  }
});
test('mauvais compte ou vidéo refusée : rien ne part', async () => {
  for (const o of [{ username: 'compte.perso' }, { comptes: [] }, { comptes: [{ id: '9' }, { id: '10' }] }, { statuts: ['ERROR'] }, { statuts: ['IN_PROGRESS'] }]) {
    const s = scene(o);
    await assert.rejects(s.lancer());
    assert.equal(s.sorti(), false);
  }
});
test('coupure pendant l’envoi : le passage suivant refuse au lieu de publier deux fois', async () => {
  const s = scene({ publieCasse: true });
  await assert.rejects(s.lancer());
  assert.deepEqual(s.notes, ['en_cours']);
  assert.throws(() => reelDuJour([{ chemin: 'l', octets, lot: { reels: [base] } }], base.date, { 'toit-1': { etat: 'en_cours' } }), /interrompu/);
});
test('étiquette IA absente en ligne : le dit', async () => {
  await assert.rejects(scene({ etiquetteVue: false }).lancer(), /SANS étiquette/);
});
test('reel du jour : pas de rattrapage, pas de doublon, pas deux le même jour', () => {
  const l = (reels) => [{ chemin: 'l', octets, lot: { reels } }];
  assert.equal(reelDuJour(l([base]), '2027-01-06', {}), null);
  assert.equal(reelDuJour(l([base]), base.date, { 'toit-1': { etat: 'publie' } }), null);
  assert.throws(() => reelDuJour(l([base, { ...base, id: 'toit-2' }]), base.date, {}), /Deux/);
  assert.equal(jourMontreal(Date.parse('2027-01-06T03:00:00Z')), '2027-01-05');
});
test('lot mal formé refusé, étiquette IA oubliée comprise', () => {
  for (const c of [{ etiquette_ia: undefined }, { legende: '' }, { video: '../secret.mp4' }, { sha256: 'x' }, { date: 'demain' }])
    assert.throws(() => verifierLot({ reels: [{ ...base, ...c }] }));
  assert.ok(verifierLot({ reels: [base] }));
});
const faux = ({ login = 'InfiniteHoldcoin', state = 'approved', contenu = octets, envNom = 'approbation' } = {}) => async (c) =>
  c.includes('/runs?') ? { workflow_runs: [{ id: 1, head_sha: 'abc' }] }
  : c.endsWith('/approvals') ? [{ state, user: { login }, environments: [{ name: envNom }] }]
  : { content: contenu.toString('base64') };
const ok = (o) => lotApprouve({ gh: faux(o), chemin: 'lots/a.json', octets, approbateur: 'InfiniteHoldcoin' });
test('approbation : seulement lui, seulement ce contenu exact', async () => {
  assert.equal(await ok({}), true);
  assert.equal(await ok({ envNom: 'Approbation' }), true);
  assert.equal(await ok({ login: 'quelquun' }), false);
  assert.equal(await ok({ state: 'rejected' }), false);
  assert.equal(await ok({ envNom: 'publication' }), false);
  assert.equal(await ok({ contenu: Buffer.from('ancien lot') }), false);
});
test('une erreur de Meta ne laisse jamais voir la clé ni le message', async () => {
  const ig = clientInstagram({ jeton: 'CLE-SECRETE', fetch: async (u, i) => {
    assert.ok(!String(u).includes('CLE-SECRETE'));
    return new Response(JSON.stringify({ error: { code: 190, message: 'token CLE-SECRETE' } }), { status: 400 });
  } });
  await assert.rejects(ig('GET', '/me/assigned_instagram_accounts'), (e) => !e.message.includes('CLE-SECRETE') && /190/.test(e.message));
});
