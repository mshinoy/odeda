// Just enough of the ZIP format to read an export: the list at the end of the file, then each
// wanted entry sliced out of the Blob, so a large archive is never held in memory whole.

export interface ZipEntry {
  name: string;
  read(): Promise<Uint8Array<ArrayBuffer>>;
}

const END = 0x06054b50;
const END64_LOCATOR = 0x07064b50;
const CENTRAL = 0x02014b50;

const view = async (blob: Blob, from: number, to: number) =>
  new DataView(await blob.slice(from, to).arrayBuffer());

export async function inflate(
  data: Blob,
  format: "deflate-raw" | "gzip",
): Promise<Uint8Array<ArrayBuffer>> {
  const stream = data.stream().pipeThrough(new DecompressionStream(format));
  return new Uint8Array(await new Response(stream).arrayBuffer());
}

export async function zipEntries(blob: Blob): Promise<ZipEntry[]> {
  const tailFrom = Math.max(0, blob.size - 65_557);
  const tail = await view(blob, tailFrom, blob.size);
  let end = tail.byteLength - 22;
  while (end >= 0 && tail.getUint32(end, true) !== END) end -= 1;
  if (end < 0) throw new Error("Not a ZIP file");
  let count = tail.getUint16(end + 10, true);
  let size = tail.getUint32(end + 12, true);
  let offset = tail.getUint32(end + 16, true);
  // Big archives keep the real numbers in the ZIP64 record.
  if (end >= 20 && tail.getUint32(end - 20, true) === END64_LOCATOR) {
    const at = Number(tail.getBigUint64(end - 12, true));
    const big = await view(blob, at, at + 56);
    count = Number(big.getBigUint64(32, true));
    size = Number(big.getBigUint64(40, true));
    offset = Number(big.getBigUint64(48, true));
  }
  const list = await view(blob, offset, offset + size);
  const entries: ZipEntry[] = [];
  let p = 0;
  for (let i = 0; i < count && list.getUint32(p, true) === CENTRAL; i++) {
    const method = list.getUint16(p + 10, true);
    let packed = list.getUint32(p + 20, true);
    const plain = list.getUint32(p + 24, true);
    const nameLength = list.getUint16(p + 28, true);
    const extraLength = list.getUint16(p + 30, true);
    const commentLength = list.getUint16(p + 32, true);
    let header = list.getUint32(p + 42, true);
    const name = new TextDecoder().decode(new Uint8Array(list.buffer, p + 46, nameLength));
    let extra = p + 46 + nameLength;
    while (extra < p + 46 + nameLength + extraLength) {
      const id = list.getUint16(extra, true);
      const length = list.getUint16(extra + 2, true);
      if (id === 1) {
        // Only the numbers that did not fit are here, in this order.
        let q = extra + 4;
        const next = () => {
          const value = Number(list.getBigUint64(q, true));
          q += 8;
          return value;
        };
        if (plain === 0xffffffff) next();
        if (packed === 0xffffffff) packed = next();
        if (header === 0xffffffff) header = next();
      }
      extra += 4 + length;
    }
    const [from, length] = [header, packed];
    entries.push({
      name,
      read: async () => {
        const local = await view(blob, from, from + 30);
        const start = from + 30 + local.getUint16(26, true) + local.getUint16(28, true);
        const data = blob.slice(start, start + length);
        if (method === 0) return new Uint8Array(await data.arrayBuffer());
        if (method !== 8) throw new Error(`Cannot unpack ${name}`);
        return inflate(data, "deflate-raw");
      },
    });
    p += 46 + nameLength + extraLength + commentLength;
  }
  return entries;
}
