import { useEffect, useState } from "react";

interface Tone {
  hue: number;
  chroma: number;
}

const BRAND: Tone = { hue: 160, chroma: 0.13 };
const MAX_CHROMA = 0.13; // the contrast of the palette in index.css holds up to here
const SAMPLE = 32;
const SECTORS = 12;

const linear = (channel: number) => {
  const c = channel / 255;
  return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
};

/** The colour axes of OKLab: their angle is the hue, their length the chroma. */
function colourAxes(red: number, green: number, blue: number): [number, number] {
  const [r, g, b] = [linear(red), linear(green), linear(blue)];
  const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b);
  const m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b);
  const s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b);
  return [
    1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s,
    0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s,
  ];
}

/** The hue that carries the most colour. Pixels vote with their chroma, so greys stay out of it. */
function dominantTone(pixels: Uint8ClampedArray): Tone {
  const sectors = Array.from({ length: SECTORS }, () => ({ votes: 0, a: 0, b: 0 }));
  for (let i = 0; i < pixels.length; i += 4) {
    const [a, b] = colourAxes(pixels[i], pixels[i + 1], pixels[i + 2]);
    const chroma = Math.hypot(a, b);
    const turn = Math.atan2(b, a) / (2 * Math.PI) + 0.5;
    const sector = sectors[Math.floor(turn * SECTORS) % SECTORS];
    sector.votes += chroma;
    sector.a += a * chroma;
    sector.b += b * chroma;
  }
  const { votes, a, b } = sectors.reduce((best, next) => (next.votes > best.votes ? next : best));
  return {
    hue: (Math.atan2(b, a) * 180) / Math.PI,
    chroma: Math.min(Math.hypot(a, b) / (votes || 1), MAX_CHROMA),
  };
}

async function readTone(url: string): Promise<Tone> {
  const image = new Image();
  image.src = url;
  await image.decode();
  const canvas = new OffscreenCanvas(SAMPLE, SAMPLE).getContext("2d")!;
  canvas.drawImage(image, 0, 0, SAMPLE, SAMPLE);
  return dominantTone(canvas.getImageData(0, 0, SAMPLE, SAMPLE).data);
}

function applyTone({ hue, chroma }: Tone) {
  document.documentElement.style.setProperty("--hue", String(hue));
  document.documentElement.style.setProperty("--chroma", String(chroma));
}

/** Colours the interface after the cover. Returns the cover once both can appear together. */
export function useCover(artworkUrl: string | null): string | null {
  const [cover, setCover] = useState<string | null>(null);
  useEffect(() => {
    let current = true;
    const show = (tone: Tone, url: string | null) => {
      if (!current) return;
      applyTone(tone);
      setCover(url);
    };
    // Canvas only reads images from its own origin, so drop the host name
    const url = artworkUrl && artworkUrl.slice(artworkUrl.indexOf("/api/"));
    if (url) readTone(url).then((tone) => show(tone, url), () => show(BRAND, null));
    else show(BRAND, null);
    return () => {
      current = false;
    };
  }, [artworkUrl]);
  return cover;
}
