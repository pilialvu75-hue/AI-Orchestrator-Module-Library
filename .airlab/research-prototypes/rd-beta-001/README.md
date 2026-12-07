# AIVEXUS — Ricerca e Sviluppo Avanzato (R&D)
## Beta laboratorio 0.1.0-beta.1 — 7 dicembre 2026

Prototipo autonomo, non una beta di AI Orchestrator. Non modifica il motore, i modelli, le modalità LOCAL/HYBRID/CLOUD, Live, i cataloghi o il control plane. Nessuna dipendenza di terze parti, rete o download automatico. Richiede Python 3.9+ (testato su Python 3.13.5, Linux). Su Windows: estrarre lo ZIP, aprire la cartella e fare doppio clic su `AVVIA_BETA.bat`; se Python non è presente, installarlo separatamente oppure usare un ambiente Python già presente. Da terminale: `python -m unittest -v`, poi `python lab.py`. Per una copia locale fidata di llama.cpp: `python lab.py --probe /percorso/llama-server` (su Windows usare il percorso all'eseguibile .exe). Non eseguire binari non fidati.

### Blocchi e limiti
- RAM/SSD: lettura reale con mmap di record immutabili, SHA-256 per cache miss, LRU con budget del solo payload. Non è un limite RSS: le pagine del sistema operativo, il buffer temporaneo e l'overhead Python restano fuori. Non modificare o troncare un file mappato. Il benchmark crea esclusivamente un proprio file temporaneo. Nessuna misura di VRAM o velocità SSD fisica.
- MoE/Engram: replay degli ID degli esperti e memoria indicizzata generica. Nessun peso neurale, routing reale o formato Engram implementato. Non è possibile aggiungere Engram a un modello incompatibile con questa architettura.
- N-gram: replay offline con verifica esatta sulla sequenza di riferimento. Le tornate teoriche non equivalgono a chiamate del modello, token/s o un guadagno end-to-end. Nessuna MTP reale.
- Sparse attention e gated delta: riferimenti numerici minimi per maschera esplicita e delta-rule scalare. Non implementano l'architettura Qwen4, i kernel produttivi o l'inferenza di modelli addestrati.
- Probe: rileva opzioni dichiarate dall'help del binario; non ne certifica il funzionamento. Il backend llama.cpp e un GGUF non sono presenti nell'ambiente dei test.

### Fonti per la qualificazione successiva
- https://github.com/ggml-org/llama.cpp/blob/master/docs/speculative.md
- https://github.com/ggml-org/llama.cpp/blob/master/docs/moe-cache.md
- https://github.com/ggml-org/llama.cpp/tree/master/tools/server
- https://github.com/NVlabs/GatedDeltaNet
- https://github.com/fla-org/flash-linear-attention

Prima di qualunque integrazione: revisione della versione upstream, provenienza/licenza, deduplica con PR correnti, test isolati con GGUF compatibile e baseline, qualità, TTFT, tok/s, RAM/PSS, VRAM, temperatura, cancellazione e fallback. Nessuna promozione di gate o assegnazione operativa; eventuale integrazione solo attraverso i cantieri e i percorsi di intake esistenti. `benchmark.json` è un risultato riproducibile con dati sintetici, non un test su ASUS/S24.
