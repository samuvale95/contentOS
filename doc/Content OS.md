
Content OS — AI Video Pipeline tier: 1 status: active categoria: software stack: [Python, FastAPI, FFmpeg, librosa, OpenCV, Claude API, DuckDB, multi-model, HTML/JS] avviato: 2025-06 ultima_revisione: 2026-07 fase_corrente: V0.5-craft-layer versione_roadmap: 8 stato_design: rivisto-post-esecuzione

# Content OS — AI Video Pipeline

## Concept

Strumento che trasforma footage video grezzo in clip pronti da pubblicare sui social, senza richiedere competenze di editing. Il creator carica il girato (o attinge dalla propria libreria indicizzata), dà una direzione tramite prompt, e il sistema propone 2-3 varianti di video montato — scene selezionate, tagli sul beat, grade uniforme, musica abbinata. Il creator sceglie la direzione e approva.

Paradigma **curative, non generative**: non si parte da zero a montare — si approva o si aggiusta ciò che l'AI ha già deciso. L'AI è il regista, il creator è il direttore creativo.

> **Frase guida del design (nord magnetico, NON promessa di marketing): "il creator approva, non monta."**

---

## ⚠️ PIVOT v8 — da talking-head pipeline a music-driven montage

**Contesto:** V0 eseguita, risultato: video non pubblicabili. La v7 prevedeva due spiegazioni (valore nel critic vs nell'editor), ma la diagnosi reale è una **terza via non contemplata**: il valore editoriale di Claude è irrilevante se manca il layer di craft. Il caso d'uso reale (montage di girato outdoor/drone con musica) ha una gerarchia di qualità diversa dal talking head per cui la pipeline era ottimizzata:

||Talking head (v7)|Music montage (reale)|
|---|---|---|
|Qualità percepita da|parole non tronche, sync labiale, sottotitoli|**tagli sul beat, continuità di movimento, coerenza colore, selezione momenti forti**|
|Componenti v7 dedicati|WhisperX, .ass, fix D/E/F|quasi nessuno (beat sync era V2, grade inesistente)|

**Conseguenze del pivot:**

- WhisperX/sottotitoli → declassati a modulo condizionale (`has_speech: true`), non più core
- Beat sync → **promosso da V2 a meccanismo centrale di V0.5**
- Color grade → nuovo componente obbligatorio in assemble
- Quality gate numerico → nuovo stadio a monte di Claude
- Il criterio "avrei pubblicato senza rifarlo?" resta LA metrica, ma si applica DOPO il craft layer: prima, misura i bug, non l'intelligenza

---

## Problema che risolve

Tre competenze distinte: saper filmare, saper montare, capire gli algoritmi. I creator sanno la prima, investono ore nella seconda, indovinano sulla terza. Il sistema comprime la seconda e informa la terza.

Con l'architettura libreria (v8): il problema si estende da "monta questa clip" a "**estrai il meglio da GB di girato accumulato**" — ogni nuovo video pesca da tutto l'archivio indicizzato, non solo dall'ultima sessione.

---

## Decisioni architetturali chiave

### 1. Scene-ID, non timestamp `[critico, invariato]`

LLM inaffidabile sui millisecondi. Claude riceve scene con ID, restituisce quali tenere e in che ordine. I timestamp reali li mette `assemble.py`. Claude = classificatore, non cronometro.

### 2. La musica è il primo input, non l'ultimo output `[NUOVO v8, critico]`

Flusso invertito: traccia scelta → `librosa` estrae beat grid e downbeat → **i punti di taglio ammissibili sono i beat**. Claude sceglie _quali_ scene e in _che ordine_; la durata di ogni clip viene quantizzata alla griglia ritmica da `assemble.py`. `snap_to_beat` promosso da campo predisposto a meccanismo centrale.

Libreria musicale locale pre-analizzata: 20-30 tracce royalty-free in cartella, librosa estrae BPM/energia/struttura una volta sola (tabella `tracks` nell'indice). Claude matcha il concept alla traccia. API Epidemic/Artlist non pubbliche → libreria locale è la strada pragmatica.

### 3. Quality gate numerico A MONTE di Claude `[NUOVO v8]`

Claude non deve giudicare qualità visiva da frame statici (vision gap massimo sul footage outdoor). Il gate scarta con metriche pure, sul downsample 320×180, prima che le scene arrivino al director:

- **Jerk del movimento**: derivata seconda dell'optical flow globale. Pan/orbit pulito = accelerazione quasi costante; correzione brusca di stick = spike. Soglia → scarto.
- **Oscillazioni/pendolamenti**: FFT sul segnale di flow — le correzioni manuali drone producono frequenze caratteristiche (0.5–2 Hz) assenti nei movimenti intenzionali.
- **Orizzonte che ruota**: stima rotazione con feature tracking (`goodFeaturesToTrack` + omografia); roll non intenzionale → scarto.
- **Trim automatico inizio/fine movimento**: i primi/ultimi ~500ms di ogni movimento drone (accelerazione/decelerazione) sono quasi sempre da buttare.
- Già esistenti: sharpness, brightness, motion_score + **stabilità** (varianza dell'optical flow: camera shake = flow caotico, pan pulito = flow coerente).

### 4. Architettura libreria + indice (RAG sul girato) `[NUOVO v8]`

Con GB di girato non si processa tutto per ogni video. Separazione **libreria** / **progetto**:

```
INGEST (una volta per girato, incrementale)
  girato grezzo → probe/CFR → downsample → scene detection
  → quality gate → metriche + frame + editorial pre-score
  → INDICE (DuckDB)

PROGETTO (ogni volta che si vuole un video)
  prompt di direzione → query sull'indice → candidate scenes
  (top N per qualità/varietà, filtri su metriche + ricerca
  semantica CLIP/SigLIP sui frame: "tramonto", "sentiero nel bosco")
  → Claude riceve solo i candidati → 2-3 timeline proposte
  → assemble in preview → scelta → render finale
```

Embeddings visivi (CLIP/SigLIP) sui frame centrali → ricerca semantica sull'archivio. L'indice cresce nel tempo; ogni video attinge da tutta la libreria.

### 5. Color grade in pipeline `[NUOVO v8]`

Due livelli in `assemble.py`:

1. **Normalizzazione per clip**: analisi istogramma luma/chroma → uniformare esposizione/contrasto tra clip girate in momenti diversi (`eq`, `colorbalance`, `colortemperature`)
2. **LUT creativa dal Channel Profile**: 2-3 look predefiniti (`lut3d=file.cube`), es. "teal&orange outdoor", "warm sunset"

Limite noto: grading "alla cieca" — per shot problematici (controluce, skin tones) non arriva al livello Resolve. Per il 90% del girato outdoor con buona luce, LUT + normalizzazione = differenza tra amatoriale e pubblicabile.

**Ramo opzionale Resolve**: per i video importanti, export timeline in FCPXML/OTIO → DaVinci Resolve (gratuito) per finishing professionale (Magic Mask, deflicker, stabilizzazione superiore, relight). La pipeline produce comunque un output completo da sola; Resolve è opzione, non passaggio obbligato. NON ricostruire correzione difetti/luce in Python — palude di mesi per risultati peggiori.

### 6. Retention toolkit (tenere l'utente attaccato) `[NUOVO v8]`

In ordine di impatto/costo:

- **Cut sul beat** — il re (vedi decisione 2)
- **Speed ramping** — slow-mo sul momento clou, speed-up sui transiti; enorme impatto retention, costo zero (`setpts` con curve)
- **Text overlay animati** — hook testuale nei primi 2s, callout; .ass avanzato o overlay PNG/WebM con alpha; standard dei social
- **Whip pan / motion match** — fine clip A con movimento veloce a destra → inizio clip B con stesso movimento; richiede 3 frame per scena per il match di direzione
- **Speed ramp transition** — accelerazione in uscita, slow-mo in entrata
- `xfade` FFmpeg per le rare dissolvenze

**Higgsfield/generativo: uso chirurgico, V2+.** Il generative B-roll sparso diluisce l'autenticità (AI fatigue 2026) — il valore del girato è che è reale. Unico caso ammesso: un singolo effetto "wow" sull'hook frame, un asset per video, solo se dopo speed ramping + overlay il bisogno persiste.

### 7. Multi-frame per scena `[rivisto v8]`

Non più frame centrale singolo: **3 frame (inizio/centro/fine)** per scena. Claude può inferire direzione dell'azione e ragionare sulla continuità tra fine di una clip e inizio della successiva — il modo economico di rendere operativo il `flow_reason`. Se non basta per l'aesthetic outdoor: opzione B (modello video nativo, es. Gemini), da decidere dopo aver misurato.

### 8. Varianti multiple con prompt di direzione `[NUOVO v8]`

Il creator dà un prompt di direzione ("energico, viaggio, payoff finale sul panorama") → Claude propone **2-3 concept**: mood musicale + BPM range + selezione scene + struttura narrativa diversi per ciascuno → 2-3 assemble in preview bassa risoluzione → il creator sceglie la direzione. Costo: 2-3 call al director + preview economiche. Trasforma la review da "accetta/rifiuta" a "scegli la direzione".

### 9. Memory layer con loop chiuso sul risultato `[ridefinito v8 — il vero moat]`

Non "impara il mio stile" in astratto: loop chiuso con dati di risultato. **Due segnali con valore diverso:**

**Segnale 1 — Feedback editoriale del creator** `[alto valore, immediato]` Ogni review: scene tenute/sostituite, tagli spostati, variante scelta. N alto (decine di micro-decisioni per video), zero ambiguità causale, disponibile da subito.

**Segnale 2 — Metriche social** `[alto valore ma sporco, lento]` Completion rate, watch time, retention, like/share. Problema: **attribuzione** (selezione scene? beat sync? orario? algoritmo?). Utilizzabile con onestà statistica da **~50+ video pubblicati**, solo per pattern grossolani. Eccezione preziosa: la **retention curve secondo-per-secondo** (TikTok/YouTube) mappata sulla timeline — "il drop al secondo 8 coincide con la scena 12, pan lento con motion_score 0.2" è un collegamento causale plausibile anche con pochi video.

**Meccanismo (niente fine-tuning):**

1. **Preference store** (DuckDB, stesse tabelle dell'indice):

```
decisions:  video_id, scene_id, proposta_da_claude, azione_utente
            (kept/replaced/trimmed/reordered), features della scena
outcomes:   video_id, platform, completion_rate, retention_curve (JSON),
            published_at, variante_scelta
```

2. **Distillazione periodica**: ogni N video, job che passa i dati a Claude → regole in linguaggio naturale con evidenza:

```yaml
learned_preferences:
  - rule: "Scarta pan lenti sotto motion_score 0.3 anche se estetici"
    evidence: "sostituiti 8/9 volte; retention drop medio -12%"
    confidence: high
  - rule: "Hook con soggetto umano > paesaggio puro"
    evidence: "variante con persona scelta 5/6 volte"
    confidence: medium
```

3. **Iniezione nel prompt**: `learned_preferences` (campo Channel Profile) nel system prompt del director. Regole **leggibili e cancellabili dal creator** — niente black box, coerente col paradigma curativo.

⚠️ **Precondizione**: il loop misura le decisioni editoriali solo quando l'esecuzione meccanica è a livello. Prima del craft layer, le metriche social dicono solo "i video amatoriali performano male".

✅ **Da fare SUBITO (costo quasi zero)**: tabelle `decisions` e `outcomes` vuote dal giorno uno + logging di ogni azione di review. Il dataset si accumula mentre si costruisce il resto. Costo oggi: due CREATE TABLE e tre righe di logging. Valore tra sei mesi: il moat.

**Nota di prodotto**: il memory layer chiuso sul risultato reale è la parte più difendibile commercialmente — un competitor non può copiarlo senza i _tuoi_ dati di pubblicazione. "Impara cosa funziona per il tuo canale" > "impara il tuo stile": promessa più forte e verificabile.

### 10. Separazione AI / backend `[invariato]`

`feedback` NON è generato da Claude — è stato del backend. Claude genera solo la decisione editoriale; Python scrive `decisions`/`outcomes`.

### 11. Multi-modello, una firma `[invariato]`

```python
def call_llm(task, payload):
    return anthropic_client.messages.create(..., max_tokens=4000)
```

---

## I tre oggetti centrali `[aggiornati v8]`

### Channel Profile

```yaml
channel_name: "Il mio canale"
description: "Contenuto raw di sport outdoor, stile documentaristico"
audience: "25-35 anni, appassionati di sport"
language: "it"
default_goal: aesthetic
pillars: [Journey, Tips, Moments, Challenge]
voice: { tone: "diretto", overlay_style: "minimalista", cta_style: "domanda al pubblico" }
platforms: { primary: tiktok, secondary: [reels] }
music_strategy: library            # default v8: la musica guida il montaggio
luts: [teal_orange_outdoor, warm_sunset]
learned_preferences: {}            # alimentato dal memory layer
```

### Platform Profile `[invariato]`

||TikTok / Reels|YouTube Shorts|YouTube Long|
|---|---|---|---|
|Hook|Frame 0–1s|Frame 0–3s|Primi 30s|
|Durata target|15–30s|45–60s|8–20 min|
|Ritmo tagli|20–40/min|10–20/min|3–8/min|
|min_clip_duration_s|1.0|1.5|2.5|
|Segnale chiave|Completion rate|Watch time|Retention graph|

Scope: V0.5/V1 solo TikTok/Reels.

### Video Goal `[invariato]`

`engagement` · `aesthetic` · `informativo` · `virality` · `conversion` · `brand_identity` · `storytelling`. Default v8: `aesthetic`.

---

## Architettura

### Struttura del progetto `[rivista v8]`

```
content-os/
  pipeline.py  config.yaml  editor_agent.md  .env  requirements.txt
  core/
    probe.py           # FFmpeg probe + CFR (fix G)
    downsample.py      # 320x180 grayscale CFR 24fps per OpenCV (fix A+G)
    frames.py          # PySceneDetect + 3 frame/scena (inizio/centro/fine)
    quality_gate.py    # NUOVO: jerk, FFT oscillazioni, roll, trim, stabilità
    audio_analysis.py  # NUOVO: librosa — beat grid, downbeat, BPM, energia
    index.py           # NUOVO: ingest incrementale → DuckDB + CLIP/SigLIP
    director.py        # call_llm() → 2-3 varianti timeline (scene_id)
    grade.py           # NUOVO: normalizzazione istogrammi + LUT
    assemble.py        # tagli quantizzati sul beat + speed ramp + overlay
                       # + grade + padding simmetrico + CFR
    transcribe.py      # WhisperX — SOLO se has_speech (declassato)
    subtitles.py       # .ass — SOLO se has_speech (declassato)
    export_otio.py     # V1+: FCPXML/OTIO per ramo Resolve
  library/
    music/             # tracce royalty-free pre-analizzate
    luts/              # file .cube
  tests/
  api/  web/  (V1+)
  io/  (input/ work/ output/)
  db/  content_os.duckdb   # indice scene + tracks + decisions + outcomes
```

### Fix tecnici — status v8

I fix v7 restano validi dove applicabili:

- **A. Downsampling** — risoluzione bassa (320×180) a 24fps, MAI frame saltati (Farneback richiede continuità temporale) → ora serve anche al quality gate
- **C → rivisto**: 3 frame per scena, non il centrale singolo
- **E. Padding simmetrico** audio+video — resta per il ramo speech; per il montage il taglio è sul beat, il problema si sposta sulla quantizzazione
- **G. CFR in ingest** — sempre critico, ancora di più con beat sync (il desync col beat si vede subito)
- **B, D, F (talking head)** — validi ma confinati al modulo speech condizionale

### Flusso di esecuzione `[rivisto v8]`

```
INGEST:  girato → probe (CFR) → downsample → frames (3/scena)
         → quality_gate → index (DuckDB + embeddings)

PROGETTO: prompt direzione + platform + goal
         → query indice → candidate scenes
         → audio_analysis (traccia/e proposte, beat grid)
         → director (2-3 varianti) → preview low-res
         → scelta creator [logging → decisions]
         → grade + assemble (beat-quantized) → output/
         → [pubblicazione → outcomes, manuale in V1]
```

---

## Schema JSON di OUTPUT (il contratto) `[esteso v8]`

Per ogni variante:

```json
{
  "variant_id": 1,
  "concept": "Energia crescente, payoff sul panorama finale",
  "music": { "track_id": "trk_014", "reason": "BPM 128 matcha il ritmo del girato, drop al sec 22 per il payoff" },
  "footage_assessment": { "goal_compatibility": "high", "issues": [], "recommendations": [], "proceed_anyway": true },
  "hook": { "scene_id": 4, "reason": "..." },
  "timeline": [
    { "order": 1, "scene_id": 4, "note": "Hook", "transition": "cut",
      "snap_to_beat": true, "speed": 1.0, "flow_reason": "...",
      "confidence": 0.92 }
  ],
  "speed_ramps": [ { "at_order": 3, "type": "slow_mo", "factor": 0.5, "reason": "momento clou" } ],
  "text_overlays": [ { "at_order": 1, "ts_offset_s": 0, "text": "...", "style": "hook" } ],
  "caption_draft": "... #hashtag",
  "total_duration_s": 28,
  "confidence": "high",
  "notes": "..."
}
```

**Generato da Claude:** tutto sopra. **Backend:** `decisions`, `outcomes`, timestamp reali, stato job.

---

## Costi API

Sostanzialmente invariati (~$0.15/video con Sonnet; ×2-3 per le varianti ma preview economiche). 50 video/mese: $10-20 nel caso varianti. Librosa/CLIP locali — gratis.

---

## Roadmap `[riordinata v8 — ordine di impatto sulla qualità percepita]`

### V0.5 — Craft layer `[prossimo weekend — il salto amatoriale→pubblicabile]`

1. **Quality gate drone/stabilità** (`quality_gate.py`) — nessun montaggio salva clip tremolanti
2. **Beat grid + tagli quantizzati** (`audio_analysis.py` + assemble) — il singolo salto di qualità più grande
3. **LUT + normalizzazione esposizione** (`grade.py`)

→ Rimisurare `would_publish` sullo stesso girato. Se ancora no, il collo di bottiglia è nella selezione scene → tornare sull'intelligenza (3 frame, continuità).

**+ subito, costo zero:** CREATE TABLE `decisions`/`outcomes` + logging review.

### V0.75 — Retention toolkit + ramo Resolve

4. **Speed ramping + text overlay hook**
5. Export FCPXML/OTIO → Resolve, confronto con output FFmpeg

### V1 — Libreria + varianti `[quando il girato cresce]`

6. Architettura indice DuckDB + ingest incrementale + CLIP/SigLIP
7. Varianti multiple (2-3) + proposta musica da libreria pre-analizzata
8. UI review (schermate v7 valide, + scelta variante) — il backend logga tutto

### V2 — Intelligenza raffinata

- Continuità di movimento con 3 frame (whip pan / motion match)
- Vision gap: decidere A (campionamento denso) vs B (modello video nativo) dopo misurazione
- Higgsfield per hook frame (solo se il bisogno persiste dopo V0.75)
- Modulo speech (WhisperX/.ass) riattivato per contenuto parlato
- Multi-modello reale

### V3 — Memory layer attivo

- Distillazione `learned_preferences` (dati accumulati da V0.5)
- Ingestione retention curve secondo-per-secondo → mapping sulla timeline
- Dashboard outcomes (CSV manuale prima, API social poi)

### V4 — SaaS `[invariato: multi-utente, primi 50 paganti]`

### V∞ `[invariato: auto-posting, trend real-time — probabilmente non realizzabile]`

---

## Open questions (vive)

- **Quantizzazione sul beat vs durata minima scena**: cosa succede quando la scena buona dura 2.1s ma il beat vuole 2.4s? Stretch leggero (setpts) vs scarto — da decidere provando.
- **CLIP/SigLIP su Apple Silicon**: throughput di indicizzazione su GB di girato — misurare.
- **Vision gap outdoor**: 3 frame bastano per la continuità di movimento? A vs B dopo misurazione.
- **Attribuzione social**: quando N è abbastanza grande per promuovere una regola da confidence medium a high?
- Trending sound: legalità uso personale vs business (invariata).
- ~~Editor vs Critic vs Director~~ → superata dal pivot: il collo di bottiglia era il craft, non l'identità del prodotto. Da rivalutare DOPO V0.5.

---

## Cosa è stato TAGLIATO (aggiornato v8)

Suno · generative B-roll sparso (Higgsfield solo hook frame, V2+) · auto-posting · analytics auto-loop ML · multi-platform V0/V1 · drag timeline UI · model_router in V0 · virality score numerico prima di V3 · feedback generato da Claude · `acrossfade` complesso · **ricostruire color correction avanzata in Python (→ ramo Resolve)** · **WhisperX come componente core (→ modulo condizionale)**.

---

## Dipendenze `[aggiornate v8]`

```
# V0.5
ffmpeg-python  scenedetect[opencv]  opencv-python  librosa  anthropic  python-dotenv  duckdb
# V1+
fastapi  uvicorn  pyyaml  python-multipart  pytest
open_clip_torch  (o siglip via transformers)   # embeddings indice
opentimelineio                                  # ramo Resolve
# moduli speech (condizionali)
whisperx
```

FFmpeg binario di sistema. CFR in ingest sempre (fix G).

---

## Storia delle revisioni

- **v1–v6**: design iterativo, 13 round di review esterne
- **v7**: design "completato", ottimizzato talking head, criterio would_publish
- **v8** `[2026-07]`: **pivot post-esecuzione.** V0 eseguita → video non pubblicabili → diagnosi: mancava il craft layer (beat sync, quality gate, grade), non l'intelligenza. Musica come primo input, quality gate numerico a monte, architettura libreria/indice (RAG sul girato), retention toolkit, memory layer ridefinito con loop chiuso sui risultati (decisions + outcomes), varianti multiple con prompt di direzione. WhisperX declassato a modulo condizionale.

---

## Connessione con altri progetti

- **Golf ball classifier** — skill condivise: computer vision, OpenCV, optical flow, quality gating numerico
- **B2B EV prospecting tool** — DuckDB + architettura a layer: l'indice della libreria segue lo stesso pattern medallion (raw → metriche → candidati)
- **Second brain / RAG** — stessa logica di indicizzazione + retrieval, applicata al girato invece che alle note

---

## Risorse

- [Anthropic API](https://docs.anthropic.com/) · [PySceneDetect](https://www.scenedetect.com/docs/) · [ffmpeg-python](https://github.com/kkroening/ffmpeg-python)
- [librosa beat tracking](https://librosa.org/doc/latest/generated/librosa.beat.beat_track.html) · [OpenCV optical flow](https://docs.opencv.org/4.x/d4/dee/tutorial_optical_flow.html)
- [open_clip](https://github.com/mlfoundations/open_clip) · [OpenTimelineIO](https://opentimelineio.readthedocs.io/)
- [FFmpeg xfade](https://trac.ffmpeg.org/wiki/Xfade) · [FFmpeg CFR](https://trac.ffmpeg.org/wiki/ChangingFrameRate) · [DaVinci Resolve](https://www.blackmagicdesign.com/products/davinciresolve)
- [WhisperX](https://github.com/m-bain/whisperX) · [.ass spec](https://aegisub.org/docs/latest/ass_tags/) (modulo speech)