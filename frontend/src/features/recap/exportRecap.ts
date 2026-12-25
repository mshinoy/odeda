// The recap as an MP4, drawn frame by frame and encoded in the browser. Nothing is uploaded.
import {
  BufferTarget,
  getFirstEncodableVideoCodec,
  Mp4OutputFormat,
  Output,
  VideoSample,
  VideoSampleSource,
} from "mediabunny";
import { exportBitrate } from "@/features/activity/export/exportPlan";
import { CODEC_PREFERENCE } from "@/features/activity/export/runExport";
import {
  drawRecap,
  loadRecapFonts,
  RECAP_SIZES,
  recapDuration,
  type RecapLook,
} from "@/features/recap/drawRecap";
import { loadTiles } from "@/features/recap/dialTiles";
import { loadLand } from "@/features/recap/places/land";
import { FPS, type RecapModel } from "@/features/recap/recapModel";

export async function exportRecap(
  model: RecapModel,
  look: RecapLook,
  onProgress: (share: number) => void,
  signal: AbortSignal,
): Promise<Blob> {
  const size = RECAP_SIZES[look.size];
  const bitrate = exportBitrate(size, FPS);
  const codec = await getFirstEncodableVideoCodec(CODEC_PREFERENCE, { ...size, bitrate });
  if (!codec) throw new Error("This browser cannot encode video. Try Chrome, Edge or Safari.");
  const canvas = document.createElement("canvas");
  canvas.width = size.width;
  canvas.height = size.height;
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("Could not make a canvas to draw the video on");
  await loadRecapFonts();
  if (look.maps && look.style === "dial") await loadTiles(model, look.theme);
  if (look.style === "dial") await loadLand().catch(() => undefined);

  const output = new Output({ format: new Mp4OutputFormat(), target: new BufferTarget() });
  // No wish for hardware: a browser without a hardware encoder would refuse the whole video.
  const source = new VideoSampleSource({ codec, bitrate });
  output.addVideoTrack(source, { frameRate: FPS });
  await output.start();
  try {
    const frames = recapDuration(model, look.style) * FPS;
    for (let i = 0; i < frames; i++) {
      if (signal.aborted) throw new DOMException("Export cancelled", "AbortError");
      drawRecap(ctx, model, look, i / FPS);
      const sample = new VideoSample(canvas, { timestamp: i / FPS, duration: 1 / FPS });
      try {
        await source.add(sample);
      } finally {
        sample.close();
      }
      onProgress((i + 1) / frames);
      // Let the page paint the progress and take a click on Cancel.
      if (i % 5 === 4) await new Promise((resolve) => setTimeout(resolve, 0));
    }
    source.close();
    await output.finalize();
  } catch (error) {
    await output.cancel().catch(() => undefined);
    throw error;
  }
  const buffer = output.target.buffer;
  if (!buffer) throw new Error("The video had no data");
  return new Blob([buffer], { type: "video/mp4" });
}
