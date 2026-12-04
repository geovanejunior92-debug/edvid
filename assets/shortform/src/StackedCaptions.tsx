/**
 * STACKED caption style — an alternative to the default single-line Karaoke.
 * Selected per-video with `captions.style: "stacked"` in edit-data.json.
 *
 * Look: words stacked vertically, tight, mixing per line — Poppins bold-italic
 * with a white→light-gray gradient, Poppins regular (smaller), Playfair serif
 * bold-italic in `captions.accent` (orange #ff5200 by default, white on the
 * reference look), Poppins bold. Emphasis words appear solo; some
 * get a hand-drawn green "pencil" ellipse. Words rise in one by one.
 *
 * Baked SFX (no Premiere): a click on every solo word, a scratch when a word is
 * circled — from public/sfx/caption-click.mp3 + caption-scratch.mp3.
 *
 * Data: ../public/caption-cues.json (helpers/caption_style.py). Immutable code,
 * data-driven — same contract as Main.tsx.
 */
import React from 'react';
import {
  AbsoluteFill,
  Audio,
  Sequence,
  staticFile,
  interpolate,
  Easing,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';
import {useF} from './fps';
import {loadFont as loadPoppins} from '@remotion/google-fonts/Poppins';
import {loadFont as loadPlayfair} from '@remotion/google-fonts/PlayfairDisplay';
import {loadFont as loadArchivoBlack} from '@remotion/google-fonts/ArchivoBlack';
import cues from '../public/caption-cues.json';
import editData from '../public/edit-data.json';
import {PencilOutline} from './PencilOutline';

const poppins = loadPoppins('normal', {weights: ['400', '700', '800', '900']});
loadPoppins('italic', {weights: ['700', '900']});
const POPPINS = poppins.fontFamily;
const playfair = loadPlayfair('italic', {weights: ['700', '900']});
loadPlayfair('normal', {weights: ['700', '900']});
const PLAYFAIR = playfair.fontFamily;
loadPoppins('italic', {weights: ['300', '400']});
loadPoppins('normal', {weights: ['300']});
const ARCHIVO = loadArchivoBlack().fontFamily;

// `captions.stackedLook: "referencia"` (2026-12-04, referência @r07qxo da Dra.
// Isabelly): tudo branco sólido com brilho suave, destaque em itálico Poppins
// FINO (não a serifada colorida), negrito largo e pesado (Archivo Black, em pé),
// linhas deslocadas para os lados e sem o círculo a lápis. Sem o campo, nada muda.
const LOOK_REF = ((editData as {captions?: {stackedLook?: string}}).captions ?? {}).stackedLook === 'referencia';
const LINE_SHIFT = [-0.07, 0.06, -0.03, 0.08]; // fração da largura, por linha

// The serif-italic accent line. Orange is the ORIGINAL look and stays the
// default, but the colour is data-driven (`captions.accent` in edit-data.json)
// since 2026-08-16: the reference this style is modelled on paints that word
// WHITE, and a hardcoded constant forced a fork of this file per project.
const ACCENT_DEFAULT = '#ff5200';
// Read here rather than from CAP below — LINE_STYLES is built before that block.
const SERIF_ACCENT =
  ((editData as {captions?: {accent?: string}}).captions ?? {}).accent || ACCENT_DEFAULT;
// undefined (not a fallback here) → PencilOutline keeps its own green default
const PENCIL_COLOR = ((editData as {captions?: {pencilColor?: string}}).captions ?? {}).pencilColor;
const WHITE_GRAD: React.CSSProperties = {
  backgroundImage: 'linear-gradient(180deg, #ffffff 0%, #ffffff 46%, #cfcfcf 100%)',
  WebkitBackgroundClip: 'text',
  backgroundClip: 'text',
  WebkitTextFillColor: 'transparent',
  color: 'transparent',
};
// 0=bold-italic, 1=regular(small), 2=serif-accent (orange by default,
// `captions.accent` overrides — white on the reference look), 3=bold
const LINE_STYLES: React.CSSProperties[] = LOOK_REF
  ? [
      {fontFamily: ARCHIVO, fontWeight: 400, fontStyle: 'normal', color: '#ffffff'},
      {fontFamily: POPPINS, fontWeight: 400, fontStyle: 'normal', color: '#ffffff'},
      {fontFamily: POPPINS, fontWeight: 300, fontStyle: 'italic', color: '#ffffff'},
      {fontFamily: ARCHIVO, fontWeight: 400, fontStyle: 'normal', color: '#ffffff'},
    ]
  : [
      {fontFamily: POPPINS, fontWeight: 900, fontStyle: 'italic', ...WHITE_GRAD},
      {fontFamily: POPPINS, fontWeight: 400, fontStyle: 'normal', ...WHITE_GRAD},
      {fontFamily: PLAYFAIR, fontWeight: 900, fontStyle: 'italic', color: SERIF_ACCENT},
      {fontFamily: POPPINS, fontWeight: 800, fontStyle: 'normal', ...WHITE_GRAD},
    ];
const SHADOW = LOOK_REF
  ? 'drop-shadow(0 0 10px rgba(0,0,0,0.45)) drop-shadow(0 2px 3px rgba(0,0,0,0.4))'
  : 'drop-shadow(0 5px 9px rgba(0,0,0,0.5))';
const SHADOW_STRONG = LOOK_REF
  ? SHADOW
  : 'drop-shadow(0 5px 10px rgba(0,0,0,0.55)) drop-shadow(0 2px 3px rgba(0,0,0,0.55))';

const easeOut = Easing.bezier(0.16, 1, 0.3, 1);
const stripPunct = (t: string) => t.replace(/[.,!?;:…"'-]/g, '');
const fitFont = (text: string, base: number, avail = 900, factor = 0.59): number => {
  const n = Math.max(1, text.trim().length);
  const est = n * base * factor;
  return est > avail ? Math.floor(avail / (n * factor)) : base;
};

// -------- config (optional overrides in edit-data.json → captions) --------
type SfxCfg = {enabled?: boolean; clickVolume?: number; scratchVolume?: number};
type CapCfg = {stackedOffsetY?: number; fontScale?: number; sfx?: SfxCfg};
const CAP = ((editData as {captions?: CapCfg}).captions ?? {}) as CapCfg;
const OFFSET_Y = CAP.stackedOffsetY ?? 0.156; // fraction of height, below center
const FONT_SCALE = CAP.fontScale ?? 1;
const SFX = CAP.sfx ?? {};
const SFX_ON = SFX.enabled !== false;
const CLICK_VOL = SFX.clickVolume ?? 0.45;
const SCRATCH_VOL = SFX.scratchVolume ?? 0.16;

type Word = {text: string; fromMs: number; toMs: number};
type CueData = {
  i: number;
  startMs: number;
  endMs: number;
  preset: 'STACK_MIXED' | 'SOLO_BIG' | 'SOLO_OUTLINE';
  exit: 'blur_up' | 'abrupt';
  styleOffset: number;
  lineStyles?: number[];
  lineBoost?: boolean[];
  lineEmph?: boolean[];
  lines: Word[][];
};

const Cue: React.FC<{cue: CueData; cueDurationFrames: number}> = ({cue, cueDurationFrames}) => {
  const frame = useCurrentFrame();
  const {fps, width, height} = useVideoConfig();
  const F = useF();

  const scale = (width / 1080) * FONT_SCALE;
  const avail = width - 180;
  const baseY = Math.round(height * OFFSET_Y);

  const ENTER = Math.max(F(3), Math.min(F(8), Math.floor(cueDurationFrames * 0.45)));
  const EXIT = Math.max(F(2), Math.min(F(7), Math.floor(cueDurationFrames * 0.35)));
  const lastLocalStart = Math.max(
    ...cue.lines.flat().map((w) => ((w.fromMs - cue.startMs) / 1000) * fps),
  );
  const exitStart = Math.max(
    cueDurationFrames - EXIT,
    Math.min(lastLocalStart + ENTER, cueDurationFrames - F(2)),
  );
  const exitProg = interpolate(frame, [exitStart, cueDurationFrames], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  let cOpacity = 1;
  let cTranslateY = 0;
  let cBlur = 0;
  if (cue.exit === 'blur_up') {
    cOpacity = 1 - exitProg;
    cTranslateY = -55 * exitProg;
    cBlur = 14 * exitProg;
  } else {
    cOpacity = frame >= cueDurationFrames - F(2) ? 0 : 1;
  }

  const wordAnim = (w: Word, strong: boolean) => {
    const localStart = ((w.fromMs - cue.startMs) / 1000) * fps;
    const enter = Math.max(F(2), Math.min(ENTER, Math.floor(exitStart - localStart - F(1))));
    const p = interpolate(frame, [localStart, localStart + enter], [0, 1], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
      easing: easeOut,
    });
    const eb = (1 - p) * 5;
    return {
      opacity: p,
      translate: `0px ${interpolate(p, [0, 1], [46, 0])}px`,
      filter: `${eb > 0.3 ? `blur(${eb}px) ` : ''}${strong ? SHADOW_STRONG : SHADOW}`,
      localStart,
    };
  };

  const container: React.CSSProperties = {
    opacity: cOpacity,
    translate: `0px ${baseY + cTranslateY}px`,
    filter: cBlur > 0.25 ? `blur(${cBlur}px)` : undefined,
    textAlign: 'center',
  };

  let inner: React.ReactNode = null;
  if (cue.preset === 'STACK_MIXED') {
    inner = (
      <div style={{display: 'flex', flexDirection: 'column', alignItems: 'center'}}>
        {cue.lines.map((line, li) => {
          const styleIdx = cue.lineStyles?.[li] ?? (li + cue.styleOffset) % LINE_STYLES.length;
          const ls = LINE_STYLES[styleIdx];
          const lineText = line.map((w) => w.text).join(' ');
          const wide = LOOK_REF && (styleIdx === 0 || styleIdx === 3);
          let size = fitFont(lineText, wide ? 74 : 86, avail / scale, wide ? 0.74 : 0.58);
          if (styleIdx === 1) size = Math.round(size * (LOOK_REF ? 0.8 : 0.72));
          if (styleIdx === 2) size = Math.round(size * 0.95);
          if (cue.lineEmph?.[li]) size = Math.round(size * 1.12);
          if (cue.lineBoost?.[li]) size = Math.round(size * 1.35);
          return (
            <div
              key={li}
              style={{
                fontSize: size * scale,
                letterSpacing: LOOK_REF ? (wide ? 0 : -0.5) : -1.5,
                lineHeight: 1.12,
                marginTop: li === 0 ? 0 : LOOK_REF ? '-0.12em' : '-0.34em',
                whiteSpace: 'pre',
                translate: LOOK_REF && cue.lines.length > 1 ? `${LINE_SHIFT[li % LINE_SHIFT.length] * width}px 0px` : undefined,
              }}
            >
              {line.map((w, wi) => {
                const a = wordAnim(w, styleIdx === 1);
                return (
                  <span
                    key={wi}
                    style={{
                      ...ls,
                      display: 'inline-block',
                      padding: '0 0.06em',
                      opacity: a.opacity,
                      translate: a.translate,
                      filter: a.filter,
                    }}
                  >
                    {w.text + (wi < line.length - 1 ? ' ' : '')}
                  </span>
                );
              })}
            </div>
          );
        })}
      </div>
    );
  } else if (cue.preset === 'SOLO_BIG' || (LOOK_REF && cue.preset === 'SOLO_OUTLINE')) {
    const w = cue.lines[0][0];
    const a = wordAnim(w, false);
    inner = (
      <div
        style={{
          ...(LOOK_REF ? {color: '#ffffff'} : WHITE_GRAD),
          fontFamily: LOOK_REF ? ARCHIVO : POPPINS,
          fontWeight: LOOK_REF ? 400 : 900,
          fontStyle: LOOK_REF ? 'normal' : 'italic',
          fontSize: (LOOK_REF ? fitFont(w.text, 104, avail / scale, 0.76) : fitFont(w.text, 150, avail / scale, 0.6)) * scale,
          letterSpacing: LOOK_REF ? 0 : -3,
          lineHeight: 1.12,
          padding: '0 0.14em',
          opacity: a.opacity,
          translate: a.translate,
          scale: String(interpolate(a.opacity, [0, 1], [0.88, 1])),
          filter: a.filter,
        }}
      >
        {w.text}
      </div>
    );
  } else {
    const w = cue.lines[0][0];
    const a = wordAnim(w, false);
    const oStart = a.localStart + F(2);
    const oEnd = Math.min(oStart + F(10), exitStart - F(1), cueDurationFrames - F(2));
    const outlineProg = interpolate(frame, [oStart, Math.max(oEnd, oStart + F(3))], [0, 1], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
    });
    inner = (
      <div style={{position: 'relative', display: 'inline-block'}}>
        {/* Green by default (PencilOutline's own default); `captions.pencilColor`
            overrides it — the all-white reference look needs a white ellipse. */}
        <PencilOutline progress={outlineProg} color={PENCIL_COLOR} />
        <span
          style={{
            ...WHITE_GRAD,
            fontFamily: POPPINS,
            fontWeight: 900,
            fontSize: fitFont(w.text, 118, (avail - 80) / scale, 0.6) * scale,
            letterSpacing: -2,
            lineHeight: 1.12,
            padding: '0 0.1em',
            opacity: a.opacity,
            translate: a.translate,
            filter: a.filter,
            display: 'inline-block',
          }}
        >
          {w.text}
        </span>
      </div>
    );
  }

  return (
    <AbsoluteFill style={{justifyContent: 'center', alignItems: 'center', padding: '0 90px'}}>
      <div style={container}>{inner}</div>
    </AbsoluteFill>
  );
};

export const StackedCaptions: React.FC = () => {
  const {fps, durationInFrames} = useVideoConfig();
  const F = useF();
  const CUES = cues as unknown as CueData[];
  return (
    <AbsoluteFill>
      {CUES.map((cue) => {
        const from = Math.round((cue.startMs / 1000) * fps);
        const end = Math.round((cue.endMs / 1000) * fps);
        const dur = Math.max(F(2), Math.min(end, durationInFrames) - from);
        if (dur <= 0) return null;
        const isSolo = cue.preset === 'SOLO_BIG' || cue.preset === 'SOLO_OUTLINE';
        const isCircled = cue.preset === 'SOLO_OUTLINE' && !LOOK_REF;
        return (
          <Sequence key={cue.i} from={from} durationInFrames={dur} layout="none">
            <Cue cue={cue} cueDurationFrames={dur} />
            {SFX_ON && isSolo ? (
              <Audio src={staticFile('sfx/caption-click.mp3')} volume={CLICK_VOL} />
            ) : null}
            {SFX_ON && isCircled ? (
              <Sequence from={F(2)} layout="none">
                <Audio src={staticFile('sfx/caption-scratch.mp3')} volume={SCRATCH_VOL} />
              </Sequence>
            ) : null}
          </Sequence>
        );
      })}
    </AbsoluteFill>
  );
};
