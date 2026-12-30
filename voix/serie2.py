"""Série 2 : chaque personnage dit son texte d'un seul souffle, pour un débit naturel ; le découpage se fait au montage.
Usage : serie2.py qwen|chatterbox. Les voix de référence sont synthétiques, aucune personne réelle n'est imitée."""
import json, sys, gc, time
from pathlib import Path
import numpy as np, soundfile as sf, torch

moteur = sys.argv[1]
sortie = Path("sortie") / f"serie2-{moteur}"
sortie.mkdir(parents=True, exist_ok=True)
NARRATEUR = "Vous êtes sur un toit. Ça sonne. Votre client va appeler qui, après ? Et si un agent IA répondait ? Vous recevez l'essentiel. On bâtit le vôtre ? Écrivez-nous."
CLIENT = "Allô ? L'eau coule du plafond ! C'est au douze, rue des Érables."
REF = {"narrateur": "Salut, moi je parle aux entrepreneurs d'ici. On travaille fort, pis on n'a pas toujours le temps de répondre au téléphone.",
       "client": "Allô ? Écoutez, j'ai un gros problème chez nous, il faudrait que quelqu'un vienne aujourd'hui."}
rapport, oreille = [], None

def garder(nom, texte, onde, hz):
    global oreille
    import librosa
    from faster_whisper import WhisperModel
    oreille = oreille or WhisperModel("small", device="cpu", compute_type="int8")
    onde = np.asarray(onde, dtype=np.float32).squeeze()
    sf.write(sortie / f"{nom}.wav", onde, hz, subtype="PCM_16")
    seg = list(oreille.transcribe(librosa.resample(onde, orig_sr=hz, target_sr=16000), language="fr", word_timestamps=True)[0])
    rapport.append({"nom": nom, "duree": round(len(onde) / hz, 2), "entendu": " ".join(s.text.strip() for s in seg),
                    "mots": [[w.word.strip(), round(w.start, 2), round(w.end, 2)] for s in seg for w in s.words]})
    print(time.strftime("%H:%M:%S"), nom, rapport[-1]["duree"], rapport[-1]["entendu"], flush=True)
    (sortie / "rapport.json").write_text(json.dumps(rapport, ensure_ascii=False, indent=1), encoding="utf-8")

if moteur == "qwen":
    from qwen_tts import Qwen3TTSModel
    charger = lambda n: Qwen3TTSModel.from_pretrained(f"Qwen/Qwen3-TTS-12Hz-1.7B-{n}", device_map="cpu", dtype=torch.bfloat16)
    m = charger("Base")
    cle = m.create_voice_clone_prompt(ref_audio="voix/ref/narrateur.wav", ref_text=REF["narrateur"])
    for i in range(3):
        torch.manual_seed(100 + i)
        o, hz = m.generate_voice_clone(text=NARRATEUR, language="French", voice_clone_prompt=cle, max_new_tokens=240)
        garder(f"narrateur-meme-{i}", NARRATEUR, o[0], hz)
    del m; gc.collect()
    m = charger("VoiceDesign")
    portraits = {
        "narrateur-vivant": (NARRATEUR, "Homme québécois dans la trentaine, voix grave et chaleureuse. Il parle comme dans une vraie conversation, avec un sourire dans la voix, un débit fluide et des intonations vivantes. Jamais un ton d'annonceur."),
        "client-homme": (CLIENT, "Homme québécois dans la quarantaine, au téléphone, vraiment paniqué, il parle vite, le souffle court."),
        "client-femme": (CLIENT, "Femme québécoise dans la quarantaine, au téléphone, stressée et pressée, débit rapide, très naturelle."),
    }
    for nom, (texte, portrait) in portraits.items():
        for i in range(2):
            torch.manual_seed(200 + i)
            o, hz = m.generate_voice_design(text=texte, instruct=portrait, language="French", max_new_tokens=240)
            garder(f"{nom}-{i}", texte, o[0], hz)
elif moteur == "chatterbox":
    charge = torch.load  # les poids publiés visent une carte graphique ; ici tout va au processeur
    torch.load = lambda *a, **k: charge(*a, **{**k, "map_location": "cpu"})
    from chatterbox.mtl_tts import ChatterboxMultilingualTTS
    m = ChatterboxMultilingualTTS.from_pretrained(device=torch.device("cpu"))
    for qui, texte in (("narrateur", NARRATEUR), ("client", CLIENT)):
        for i, (vie, cfg) in enumerate([(0.5, 0.5), (0.7, 0.3)]):
            torch.manual_seed(300 + i)
            o = m.generate(texte, language_id="fr", audio_prompt_path=f"voix/ref/{qui}.wav", exaggeration=vie, cfg_weight=cfg)
            garder(f"{qui}-{i}", texte, o.numpy(), m.sr)
else:
    sys.exit("Moteur inconnu : " + moteur)
