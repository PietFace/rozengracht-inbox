// Geeft het geluid van de microfoon in blokken van 2048 samples door aan de pagina.
class Opname extends AudioWorkletProcessor {
  constructor() { super(); this.buf = new Float32Array(2048); this.n = 0; }
  process(inputs) {
    const kanaal = inputs[0] && inputs[0][0];
    if (!kanaal) return true;
    for (let i = 0; i < kanaal.length; i++) {
      this.buf[this.n++] = kanaal[i];
      if (this.n === this.buf.length) { this.port.postMessage(this.buf.slice()); this.n = 0; }
    }
    return true;
  }
}
registerProcessor("opname", Opname);
