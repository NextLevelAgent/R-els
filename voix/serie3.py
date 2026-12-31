"""Série 3 : l'IA et la cliente, avec la méthode du narrateur retenu.
On dessine une voix sur une phrase modèle, puis elle dit tout son texte d'un seul souffle.
Usage : serie3.py ia-1|ia-2|cliente-1|cliente-2|client-3|client-4|client-5. Voix synthétiques, aucune personne réelle n'est imitée."""
import difflib, gc, json, re, sys, time, unicodedata
from pathlib import Path
import librosa, numpy as np, soundfile as sf, torch
from faster_whisper import WhisperModel
from qwen_tts import Qwen3TTSModel

lot = sys.argv[1]
sortie = Path("sortie") / f"serie3-{lot}"
sortie.mkdir(parents=True, exist_ok=True)
IA = "Bonjour, ici l'assistant automatisé. Je vous écoute. C'est urgent, je le note. Votre adresse ? Merci. J'avertis l'équipe tout de suite."
CLIENTE = "L'eau coule du plafond ! C'est au douze, rue des Érables."
M_IA = "Bonjour et merci de votre appel. Je prends vos informations, puis je les transmets à l'équipe sans attendre. Est-ce que je peux avoir votre nom ?"
M_CL = "Allô, oui, bonjour ! Écoutez, j'ai un gros problème chez nous, ça coule partout, il faudrait vraiment que quelqu'un vienne aujourd'hui."
LOTS = {
    "ia-1": (IA, M_IA, {
        "ia-posee": "Femme dans la trentaine, voix douce et posée, sourire léger, articulation très claire, débit régulier et fluide. Assistante vocale haut de gamme.",
        "ia-vive": "Jeune femme, voix claire et lumineuse, énergique et rassurante, débit fluide de conversation, très naturelle."}),
    "ia-2": (IA, M_IA, {
        "ia-homme": "Homme dans la trentaine, voix calme, chaude et moderne, articulation très claire, débit fluide. Assistant vocal haut de gamme.",
        "ia-grave": "Femme dans la quarantaine, voix basse et veloutée, calme et sûre d'elle, débit fluide, articulation très claire."}),
    "cliente-1": (CLIENTE, M_CL, {
        "cliente-pressee": "Femme québécoise dans la quarantaine, au téléphone, inquiète et pressée, voix naturelle de tous les jours, débit rapide.",
        "cliente-agee": "Femme québécoise dans la soixantaine, au téléphone, voix chaude un peu fatiguée, inquiète, ton de conversation naturel."}),
    "cliente-2": (CLIENTE, M_CL, {
        "cliente-jeune": "Jeune femme québécoise dans la vingtaine, au téléphone, surprise et stressée, voix claire, ton spontané de conversation.",
        "client-homme": "Homme québécois dans la quarantaine, au téléphone, inquiet et pressé, voix naturelle de tous les jours, ton de conversation."}),
}
# Deuxième tour du client : texte plus long pour un ton de conversation (on ne garde que les deux
# répliques au montage), consignes en anglais, et hauteur de voix vérifiée (hommes sous 165 Hz).
CLIENT_LONG = "Oui, bonjour. Euh, j'ai un problème. L'eau coule du plafond ! Mon adresse ? C'est au douze, rue des Érables. Merci, là."
M_HO = "Oui, bonjour. Bon, écoutez, j'ai un problème chez nous, le toit coule, pis je sais pas trop qui appeler. Est-ce que quelqu'un pourrait passer aujourd'hui ?"
LOTS |= {
    "client-3": (CLIENT_LONG, M_HO, {
        "homme-calme": "Adult man, about 45, deep low-pitched male voice, French Canadian from Quebec. Casual real phone conversation, slightly worried but calm, relaxed everyday delivery, not acted.",
        "homme-age": "Older man, about 62, deep gravelly male voice, French Canadian from Quebec. Casual real phone conversation, a bit annoyed, unhurried, not acted."}),
    "client-4": (CLIENT_LONG, M_HO, {
        "homme-jeune": "Young man, about 30, warm baritone male voice, French Canadian from Quebec. Casual real phone conversation, surprised and concerned, natural rhythm, not acted.",
        "homme-presse": "Adult man, about 40, low male voice, French Canadian from Quebec. Talking on the phone, urgent and direct, quick natural pace, not shouting, not acted."}),
    "client-5": (CLIENT_LONG, M_HO, {
        "femme-calme": "Adult woman, about 45, low alto female voice, French Canadian from Quebec. Casual real phone conversation, slightly worried but composed, relaxed everyday delivery, not acted.",
        "femme-agee": "Older woman, about 65, low warm slightly husky female voice, French Canadian from Quebec. Casual real phone conversation, concerned, unhurried, not acted."}),
}
texte, modele, portraits = LOTS[lot]
oreille = WhisperModel("small", device="cpu", compute_type="int8")
net = lambda t: re.sub(r"[^a-z0-9]+", " ", unicodedata.normalize("NFD", t.lower().replace("douze", "12")).encode("ascii", "ignore").decode()).split()
rapport = []

def hauteur(onde, hz):
    f = librosa.pyin(librosa.resample(np.asarray(onde, dtype=np.float32).squeeze(), orig_sr=hz, target_sr=16000), fmin=60, fmax=400, sr=16000)[0]
    return float(np.nanmedian(f))

def charger(n):
    return Qwen3TTSModel.from_pretrained(f"Qwen/Qwen3-TTS-12Hz-1.7B-{n}", device_map="cpu", dtype=torch.bfloat16)

def garder(nom, attendu, onde, hz):
    onde = np.asarray(onde, dtype=np.float32).squeeze()
    sf.write(sortie / f"{nom}.wav", onde, hz, subtype="PCM_16")
    seg = list(oreille.transcribe(librosa.resample(onde, orig_sr=hz, target_sr=16000), language="fr", word_timestamps=True)[0])
    entendu = " ".join(s.text.strip() for s in seg)
    accord = difflib.SequenceMatcher(None, net(attendu), net(entendu)).ratio()
    rapport.append({"nom": nom, "duree": round(len(onde) / hz, 2), "accord": round(accord, 3), "hz": round(hauteur(onde, hz)), "entendu": entendu,
                    "mots": [[w.word.strip(), round(w.start, 2), round(w.end, 2)] for s in seg for w in s.words]})
    (sortie / "rapport.json").write_text(json.dumps(rapport, ensure_ascii=False, indent=1), encoding="utf-8")
    print(time.strftime("%H:%M:%S"), nom, rapport[-1]["duree"], rapport[-1]["accord"], rapport[-1]["hz"], entendu, flush=True)
    return accord

m, refs = charger("VoiceDesign"), {}
for nom, portrait in portraits.items():
    mieux = -2
    for i in range(4 if nom.startswith("homme") else 2):  # on garde le mieux compris
        torch.manual_seed(400 + i)
        o, hz = m.generate_voice_design(text=modele, instruct=portrait, language="French", max_new_tokens=240)
        a = garder(f"modele-{nom}-{i}", modele, o[0], hz)
        if nom.startswith("homme") and rapport[-1]["hz"] > 165: a -= 1  # ce n'est pas une voix d'homme
        if a > mieux: mieux, refs[nom] = a, (o[0], hz)
        if a > 0.95: break
del m; gc.collect()
m = charger("Base")
for nom, ref in refs.items():
    cle = m.create_voice_clone_prompt(ref_audio=ref, ref_text=modele)
    for i in range(4):
        torch.manual_seed(500 + i)
        o, hz = m.generate_voice_clone(text=texte, language="French", voice_clone_prompt=cle, max_new_tokens=240)
        garder(f"{nom}-{i}", texte, o[0], hz)
