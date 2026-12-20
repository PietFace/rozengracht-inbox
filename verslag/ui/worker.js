// Spraakherkenning (Whisper) in een eigen thread. Alle bestanden komen van dit programma op deze pc:
// de code uit /vendor/, het model uit /model/. Er is geen verbinding met internet mogelijk (zie CSP).
let pipe = null;

self.onmessage = async (e) => {
  const m = e.data;
  try {
    if (m.type === "laad") {
      const tf = await import("/vendor/transformers.web.js");
      const env = tf.env;
      env.allowRemoteModels = false;
      env.allowLocalModels = true;
      env.localModelPath = "/model/";
      env.useBrowserCache = false;
      const wasm = env.backends.onnx.wasm;
      wasm.wasmPaths = "/vendor/";
      wasm.numThreads = self.crossOriginIsolated ? Math.max(1, Math.min(4, (navigator.hardwareConcurrency || 2) - 1)) : 1;
      pipe = await tf.pipeline("automatic-speech-recognition", m.model, {
        dtype: "q8",
        device: "wasm",
        progress_callback: (p) => postMessage({ type: "voortgang", p }),
      });
      postMessage({ type: "klaar" });
    } else if (m.type === "herken") {
      const uit = await pipe(m.audio, { language: "dutch", task: "transcribe", chunk_length_s: 30 });
      postMessage({ type: "tekst", id: m.id, tekst: (uit.text || "").trim() });
    }
  } catch (err) {
    postMessage({ type: "fout", id: m.id, fout: String((err && err.message) || err) });
  }
};
