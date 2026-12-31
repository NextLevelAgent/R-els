"""Série 4 : la voix « homme jeune » retenue, avec un ton stressé et le même timbre.
Usage : serie4.py texte|dessin. « texte » : la voix retenue dit un texte plus tendu.
« dessin » : on dessine la même personne en état de stress, puis on garde les prises au timbre le plus proche.
Voix synthétiques, aucune personne réelle n'est imitée."""
import gc, json, sys, time
from pathlib import Path
import librosa, numpy as np, soundfile as sf, torch
from faster_whisper import WhisperModel
from qwen_tts import Qwen3TTSModel

lot = sys.argv[1]
sortie = Path("sortie") / f"serie4-{lot}"
sortie.mkdir(parents=True, exist_ok=True)
MODELE = "Oui, bonjour. Bon, écoutez, j'ai un problème chez nous, le toit coule, pis je sais pas trop qui appeler. Est-ce que quelqu'un pourrait passer aujourd'hui ?"
RETENU = "Oui, bonjour. Euh, j'ai un problème. L'eau coule du plafond ! Mon adresse ? C'est au douze, rue des Érables. Merci, là."
TEXTES = {"a": "Allô ? Oui, vite ! L'eau coule du plafond ! Ça coule partout ! C'est au douze, rue des Érables ! Dépêchez-vous, s'il vous plaît !",
          "b": "Oh non, non, non... Allô ? L'eau coule du plafond ! Mon adresse ? Euh, c'est au douze, rue des Érables ! Faites vite !"}
PORTRAITS = {
    "a": "Young man, about 30, warm baritone male voice, French Canadian from Quebec. On the phone in a real emergency: stressed, breathless, speaking fast, voice tense and slightly shaky. Realistic, not theatrical, not shouting.",
    "b": "Young man, about 30, warm baritone male voice, French Canadian from Quebec. Panicked real phone call, water is pouring into his house, short breath, rushed words, rising pitch. Believable, not theatrical."}
oreille = WhisperModel("small", device="cpu", compute_type="int8")
rapport, empreinte = [], {}

def charger(n):
    return Qwen3TTSModel.from_pretrained(f"Qwen/Qwen3-TTS-12Hz-1.7B-{n}", device_map="cpu", dtype=torch.bfloat16)

def ecrire():
    (sortie / "rapport.json").write_text(json.dumps(rapport, ensure_ascii=False, indent=1), encoding="utf-8")

def garder(nom, onde, hz):
    onde = np.asarray(onde, dtype=np.float32).squeeze()
    sf.write(sortie / f"{nom}.wav", onde, hz, subtype="PCM_16")
    son = librosa.resample(onde, orig_sr=hz, target_sr=16000)
    seg = list(oreille.transcribe(son, language="fr", word_timestamps=True)[0])
    f = librosa.pyin(son, fmin=60, fmax=450, sr=16000)[0]
    rapport.append({"nom": nom, "duree": round(len(onde) / hz, 2), "hz": round(float(np.nanmedian(f))), "entendu": " ".join(s.text.strip() for s in seg),
                    "mots": [[w.word.strip(), round(w.start, 2), round(w.end, 2)] for s in seg for w in s.words]})
    print(time.strftime("%H:%M:%S"), nom, rapport[-1]["duree"], rapport[-1]["hz"], rapport[-1]["entendu"], flush=True)
    ecrire()
    return onde, hz

def trait(m, ref):  # empreinte du timbre, donnée par le modèle lui-même
    c = m.create_voice_clone_prompt(ref_audio=ref, x_vector_only_mode=True)
    c = c[0] if isinstance(c, (list, tuple)) else c
    return torch.nn.functional.normalize(torch.as_tensor(c.ref_spk_embedding).float().flatten(), dim=0)

prises = {}
if lot == "dessin":
    m = charger("VoiceDesign")
    for p, portrait in PORTRAITS.items():
        for i in range(4):
            torch.manual_seed(600 + i)
            o, hz = m.generate_voice_design(text=TEXTES[p], instruct=portrait, language="French", max_new_tokens=260)
            prises[f"dessin-{p}-{i}"] = garder(f"dessin-{p}-{i}", o[0], hz)
    del m; gc.collect()
    m = charger("Base")
else:
    m = charger("Base")
    for r, (son, texte) in {"modele": ("voix/ref/homme-jeune-modele.wav", MODELE), "retenu": ("voix/ref/homme-jeune.wav", RETENU)}.items():
        cle = m.create_voice_clone_prompt(ref_audio=son, ref_text=texte)
        for p, t in TEXTES.items():
            for i in range(3):
                torch.manual_seed(700 + i)
                o, hz = m.generate_voice_clone(text=t, language="French", voice_clone_prompt=cle, max_new_tokens=260)
                prises[f"{r}-{p}-{i}"] = garder(f"{r}-{p}-{i}", o[0], hz)
try:
    cible = trait(m, "voix/ref/homme-jeune.wav")
    for r in rapport:
        r["timbre"] = round(float(cible @ trait(m, prises[r["nom"]])), 3)
        print(r["nom"], "timbre", r["timbre"], flush=True)
    ecrire()
except Exception as e:  # la mesure est un plus : les prises restent bonnes sans elle
    print("Mesure du timbre impossible :", repr(e), flush=True)
