# AIVEXUS R&D — Beta 003 (2026-12-07)
Laboratorio indipendente, Python 3.9+, nessun download di modelli o motori. Include integralmente Beta 002. Non modifica AI Orchestrator, le priorità, o le configurazioni.

1. Chiudere AI Orchestrator. Estrarre lo ZIP in una cartella nuova. Avviare AVVIA_003.bat.
2. Scegliere 1 (CPU), poi 1 (test base). Il modello Qwen2.5 3B Q4_K_M già usato è proposto per primo se rilevato nella cartella models di Documenti/OneDrive. Premere Invio per sceglierlo. Confermare i percorsi locali fidati con s e Invio.
3. Attendere la fine del test e inviare il file rd003-cpu-*.json. Se fallisce prima di creare il JSON, inviare lo screenshot. Non occorre ripetere Beta 002.
4. CUDA e Vulkan si avviano separatamente, soltanto dopo verifica del primo test CPU. Richiedono nvidia-smi, una singola GPU NVIDIA identificata con --list-devices e VRAM libera >= dimensione GGUF + 2 GiB. La stessa soglia vale per RAM disponibile. Non è garanzia contro OOM. I backend non supportati sono saltati/falliti esplicitamente; non c'è fallback automatico. Gli altri produttori GPU non sono supportati da questo pilota.

Test base: tre prompt fissi (ripetitivo 128, italiano 256, codice 512 token massimi, non lunghezze forzate); due tornate con ordine invertito, processi separati e warm-up escluso, temperatura zero, contesto 2048, nessun download. Il menu 2 prova le strategie n-gram dichiarate dall'help del backend; --full da CLI incrocia tutti i prompt con tutte le lunghezze. Non usare il menu esteso prima del test base.

Il JSON riporta t/s, tempo totale, latenza client del primo evento SSE con testo/token, conteggi e hash del testo, confronto token quando completi; draft_n/draft_n_accepted solo se esposti e validi (null = sconosciuto). RAM: campioni di memoria disponibile del sistema. GPU: memoria totale usata e temperatura NVIDIA campionate, NON consumo esclusivo del processo. L'offload richiesto non prova quello effettivo: gpu_offload_verified richiede una riga di log di layer offloaded; se assente, non attribuire le prestazioni alla GPU. Il wrapper Windows può avere processi figli: il runner tenta di terminare l'albero del processo avviato; nessun test reale di questa pulizia su Windows 003. I processi mock Linux non provano il supporto SSE del backend installato.

La prima prova fisica 002 ha mediana +0,2853%, 6/6 testi e token identici; accelerazione significativa non dimostrata. Nessuna promozione di N-gram nel motore. I risultati 003 non sono certificazione di qualità, RAM/VRAM o stabilità: le prove reali sono ancora necessarie.

Riferimenti: https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md ; https://github.com/ggml-org/llama.cpp/blob/master/docs/speculative.md
