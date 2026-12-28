/**
 * Zero-copy binary decoders for South America Weather WLG1 (H3 grid) and WLF1 (weather frame).
 */

const MISSING_I16 = -32768;
const MISSING_U16 = 65535;

function readMagic(view) {
  return String.fromCharCode(
    view.getUint8(0),
    view.getUint8(1),
    view.getUint8(2),
    view.getUint8(3)
  );
}

/**
 * Decode a WLG1 H3 grid buffer into hex cell strings and an O(1) lookup map.
 * @param {ArrayBuffer} buffer
 */
export function decodeGrid(buffer) {
  if (buffer.byteLength < 12) {
    throw new Error("Grid payload too short");
  }
  const view = new DataView(buffer);
  const magic = readMagic(view);
  if (magic !== "WLG1") {
    throw new Error(`Invalid grid magic: ${magic}`);
  }
  const resolution = view.getUint8(4);
  const version = view.getUint8(5);
  if (version !== 1) {
    throw new Error(`Unsupported grid version: ${version}`);
  }
  const count = view.getUint32(8, true);
  const expected = 12 + count * 8;
  if (buffer.byteLength !== expected) {
    throw new Error(`Grid size mismatch: ${buffer.byteLength} != ${expected}`);
  }

  const cells = new Array(count);
  const indexByCell = new Map();
  let offset = 12;
  for (let i = 0; i < count; i += 1) {
    const low = view.getUint32(offset, true);
    const high = view.getUint32(offset + 4, true);
    offset += 8;
    // Canonical 15-hex-char H3 index without BigInt overhead in hot loops
    const hex = high.toString(16) + low.toString(16).padStart(8, "0");
    cells[i] = hex;
    indexByCell.set(hex, i);
  }

  return { resolution, count, cells, indexByCell };
}

/**
 * Decode a WLF1 weather frame buffer into typed arrays (zero per-cell object allocation).
 * @param {ArrayBuffer} buffer
 */
export function decodeFrame(buffer) {
  if (buffer.byteLength < 12) {
    throw new Error("Frame payload too short");
  }
  const view = new DataView(buffer);
  const magic = readMagic(view);
  if (magic !== "WLF1") {
    throw new Error(`Invalid frame magic: ${magic}`);
  }
  const resolution = view.getUint8(4);
  const version = view.getUint8(5);
  if (version !== 1) {
    throw new Error(`Unsupported frame version: ${version}`);
  }
  const stepHours = view.getUint16(6, true);
  const count = view.getUint32(8, true);
  const expected = 12 + count * 8;
  if (buffer.byteLength !== expected) {
    throw new Error(`Frame size mismatch: ${buffer.byteLength} != ${expected}`);
  }

  const t2m = new Float32Array(count);
  const tp = new Float32Array(count);
  const u10 = new Float32Array(count);
  const v10 = new Float32Array(count);
  const windKmh = new Float32Array(count);

  let offT = 12;
  let offP = offT + count * 2;
  let offU = offP + count * 2;
  let offV = offU + count * 2;

  for (let i = 0; i < count; i += 1) {
    const rawT = view.getInt16(offT, true);
    const rawP = view.getUint16(offP, true);
    const rawU = view.getInt16(offU, true);
    const rawV = view.getInt16(offV, true);
    offT += 2;
    offP += 2;
    offU += 2;
    offV += 2;

    t2m[i] = rawT === MISSING_I16 ? NaN : rawT / 10;
    tp[i] = rawP === MISSING_U16 ? NaN : rawP / 10;
    const u = rawU === MISSING_I16 ? NaN : rawU / 10;
    const v = rawV === MISSING_I16 ? NaN : rawV / 10;
    u10[i] = u;
    v10[i] = v;
    windKmh[i] = Number.isNaN(u) || Number.isNaN(v) ? NaN : Math.hypot(u, v) * 3.6;
  }

  return { resolution, stepHours, count, t2m, tp, u10, v10, windKmh };
}
