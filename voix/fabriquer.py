"""Fabrique les répliques d'un Reel avec une voix libre. Usage : fabriquer.py qwen-preset|qwen-dessin|kokoro"""
import json, sys, gc
from pathlib import Path
import numpy as np, soundfile as sf

moteur = sys.argv[1]
lignes = json.loads(Path("voix/repliques.json").read_text(encoding="utf-8"))
sortie = Path("sortie") / moteur
sortie.mkdir(parents=True, exist_ok=True)

_oreille = None
def note(texte, onde, hz):
    """Fait réécouter la prise par Whisper : 1 = chaque mot compris."""
    global _oreille
    import difflib, re, unicodedata, librosa
    from faster_whisper import WhisperModel
    _oreille = _oreille or WhisperModel("small", device="cpu", compute_type="int8")
    son = librosa.resample(np.asarray(onde, dtype=np.float32).squeeze(), orig_sr=hz, target_sr=16000)
    entendu = " ".join(s.text for s in _oreille.transcribe(son, language="fr", beam_size=5)[0]).strip()
    net = lambda t: re.sub(r"[^a-z0-9]+", " ", unicodedata.normalize("NFD", t.lower().replace("douze", "12")).encode("ascii", "ignore").decode()).split()
    accord = difflib.SequenceMatcher(None, net(texte), net(entendu)).ratio()
    duree = len(son) / 16000
    if duree > 1.2 + len(texte) / 9: accord -= 0.5  # prise qui déraille
    return accord, entendu, duree

rapport = []
def choisir(ligne, produire, essais=4):
    """Garde la prise la mieux comprise ; à égalité, la plus courte."""
    prises = []
    for i in range(essais):
        onde, hz = produire(i)
        accord, entendu, duree = note(ligne["texte"], onde, hz)
        prises.append((round(accord, 2), -duree, entendu, onde, hz))
        if accord > 0.99 and i >= 1: break
    accord, duree, entendu, onde, hz = max(prises, key=lambda p: (p[0], p[1]))
    rapport.append({"id": ligne["id"], "texte": ligne["texte"], "entendu": entendu, "accord": accord, "prises": len(prises)})
    ecrire(ligne, onde, hz)

def ecrire(ligne, onde, hz):
    onde = np.asarray(onde, dtype=np.float32).squeeze()
    sf.write(sortie / f"{ligne['id']}-{ligne['role']}.wav", onde, hz, subtype="PCM_16")
    print(ligne["id"], round(len(onde) / hz, 2), "s", flush=True)

def graine(n):
    import torch
    torch.manual_seed(n)

def qwen(nom):
    import torch
    from qwen_tts import Qwen3TTSModel
    torch.manual_seed(7)
    return Qwen3TTSModel.from_pretrained(f"Qwen/Qwen3-TTS-12Hz-1.7B-{nom}", device_map="cpu", dtype=torch.bfloat16)

if moteur == "qwen-preset":
    m = qwen("CustomVoice")
    voix = {"narrateur": ("Ryan", "Ton chaleureux et direct, comme à un ami."),
            "agent": ("Serena", "Calme, polie, rassurante, articulation très claire."),
            "client": ("Aiden", "Pressé et inquiet.")}
    for l in lignes:
        qui, ton = voix[l["role"]]
        def produire(i, l=l, qui=qui, ton=ton):
            graine(int(l["id"]) * 10 + i)
            ondes, hz = m.generate_custom_voice(text=l["texte"], speaker=qui, language="French", instruct=ton, max_new_tokens=90)
            return ondes[0], hz
        choisir(l, produire)

elif moteur == "qwen-dessin":
    # On dessine une voix par rôle, puis on la garde identique sur toutes ses répliques.
    voix = {
        "narrateur": ("Homme québécois dans la trentaine, voix grave et chaleureuse, accent canadien-français, ton naturel et direct.",
                      "Salut, moi je parle aux entrepreneurs d'ici. On travaille fort, pis on n'a pas toujours le temps de répondre au téléphone."),
        "agent": ("Femme dans la trentaine, voix douce, posée et professionnelle, accent canadien-français léger, articulation très claire.",
                  "Bonjour et merci de votre appel. Je prends vos informations et je les transmets à l'équipe sans attendre."),
        "client": ("Homme québécois dans la cinquantaine, voix un peu rauque, pressé et inquiet, accent canadien-français.",
                   "Allô ? Écoutez, j'ai un gros problème chez nous, il faudrait que quelqu'un vienne aujourd'hui."),
    }
    m = qwen("VoiceDesign"); modeles = {}
    for role, (portrait, texte) in voix.items():
        ondes, hz = m.generate_voice_design(text=texte, instruct=portrait, language="French", max_new_tokens=300)
        modeles[role] = (ondes[0], hz, texte)
        sf.write(sortie / f"modele-{role}.wav", ondes[0], hz, subtype="PCM_16")
    del m; gc.collect()
    m = qwen("Base")
    cles = {r: m.create_voice_clone_prompt(ref_audio=(o, hz), ref_text=t) for r, (o, hz, t) in modeles.items()}
    for l in lignes:
        def produire(i, l=l):
            graine(int(l["id"]) * 10 + i)
            ondes, hz = m.generate_voice_clone(text=l["texte"], language="French", voice_clone_prompt=cles[l["role"]], max_new_tokens=90)
            return ondes[0], hz
        choisir(l, produire)

elif moteur == "kokoro":
    from kokoro import KPipeline
    p = KPipeline(lang_code="f", repo_id="hexgrad/Kokoro-82M")
    for l in lignes:
        choisir(l, lambda i, l=l: (np.concatenate([np.asarray(r.audio) for r in p(l["texte"], voice="ff_siwis")]), 24000), essais=1)
else:
    sys.exit("Moteur inconnu : " + moteur)

(sortie / "rapport.json").write_text(json.dumps(rapport, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(rapport, ensure_ascii=False, indent=1))
