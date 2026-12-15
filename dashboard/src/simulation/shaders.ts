export const WAVEFRONT_VERTEX = /* glsl */ `
  varying vec2 vUv;
  void main() {
    vUv = uv;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`;

export const WAVEFRONT_FRAGMENT = /* glsl */ `
  uniform float uTime;
  uniform vec3 uColor;
  uniform float uOpacity;
  uniform float uReducedMotion;
  varying vec2 vUv;

  void main() {
    vec2 centered = vUv - 0.5;
    float dist = length(centered) * 2.0; // 0 at center, 1 at edge
    if (dist > 1.0) discard;

    float phase = uReducedMotion > 0.5 ? 0.35 : fract(uTime * 0.38);
    // Three staggered concentric pulses
    float rings = 0.0;
    for (int i = 0; i < 3; i++) {
      float offset = fract(phase + float(i) * 0.3333);
      float ringDist = abs(dist - offset);
      float ring = smoothstep(0.045, 0.0, ringDist);
      float fade = (1.0 - offset) * smoothstep(0.02, 0.14, offset);
      rings += ring * fade;
    }

    float centerGlow = smoothstep(0.22, 0.0, dist) * 0.35;
    float alpha = (rings * 0.72 + centerGlow) * uOpacity * (1.0 - smoothstep(0.82, 1.0, dist));
    if (alpha < 0.005) discard;
    gl_FragColor = vec4(uColor, alpha);
  }
`;

export const SIGNAL_PULSE_VERTEX = /* glsl */ `
  attribute float aProgress;
  varying float vProgress;
  void main() {
    vProgress = aProgress;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`;

export const SIGNAL_PULSE_FRAGMENT = /* glsl */ `
  uniform float uTime;
  uniform vec3 uColor;
  uniform float uBaseOpacity;
  uniform float uPulseSpeed;
  uniform float uObstructionT; // > 1.0 if not obstructed, 0..1 if obstructed
  uniform float uHighlight;
  uniform float uReducedMotion;
  varying float vProgress;

  void main() {
    float attenuated = vProgress > uObstructionT ? 0.22 : 1.0;

    // Dashed attenuation look past obstruction point
    float dash = 1.0;
    if (vProgress > uObstructionT) {
      dash = step(0.45, fract(vProgress * 22.0));
    }

    float pulse = 0.0;
    if (uReducedMotion < 0.5) {
      float p1 = fract(vProgress * 2.0 - uTime * uPulseSpeed);
      float p2 = fract(vProgress * 2.0 - uTime * uPulseSpeed + 0.5);
      pulse = exp(-pow(p1 - 0.5, 2.0) * 65.0) + exp(-pow(p2 - 0.5, 2.0) * 65.0) * 0.7;
    } else {
      pulse = 0.25;
    }

    float brightness = 1.0 + uHighlight * 0.65;
    float alpha = (uBaseOpacity * attenuated * dash + pulse * 0.78 * attenuated) * brightness;
    alpha = clamp(alpha, 0.0, 1.0);
    vec3 col = mix(uColor, vec3(0.95, 0.99, 1.0), clamp(pulse * 0.55 * attenuated, 0.0, 0.7));
    gl_FragColor = vec4(col, alpha);
  }
`;

export const PARTICLES_VERTEX = /* glsl */ `
  uniform float uTime;
  uniform float uPixelRatio;
  uniform float uReducedMotion;
  attribute float aScale;
  attribute float aPhase;
  varying float vAlpha;

  void main() {
    vec3 pos = position;
    if (uReducedMotion < 0.5) {
      pos.y += sin(uTime * 0.35 + aPhase) * 0.45;
      pos.x += cos(uTime * 0.22 + aPhase * 1.3) * 0.35;
    }
    vec4 mvPosition = modelViewMatrix * vec4(pos, 1.0);
    gl_PointSize = aScale * uPixelRatio * (110.0 / max(10.0, -mvPosition.z));
    vAlpha = 0.16 + 0.14 * sin(uTime * 0.6 + aPhase);
    gl_Position = projectionMatrix * mvPosition;
  }
`;

export const PARTICLES_FRAGMENT = /* glsl */ `
  uniform vec3 uColor;
  varying float vAlpha;

  void main() {
    float d = length(gl_PointCoord - vec2(0.5));
    if (d > 0.5) discard;
    float soft = smoothstep(0.5, 0.05, d);
    gl_FragColor = vec4(uColor, soft * vAlpha);
  }
`;

export const GRID_VERTEX = /* glsl */ `
  varying vec3 vWorldPos;
  void main() {
    vec4 worldPosition = modelMatrix * vec4(position, 1.0);
    vWorldPos = worldPosition.xyz;
    gl_Position = projectionMatrix * viewMatrix * worldPosition;
  }
`;

export const GRID_FRAGMENT = /* glsl */ `
  uniform vec3 uGridColor;
  uniform vec3 uMajorColor;
  varying vec3 vWorldPos;

  void main() {
    vec2 coord = vWorldPos.xz;
    vec2 minorGrid = abs(fract(coord / 5.0 - 0.5) - 0.5) / fwidth(coord / 5.0);
    float minorLine = 1.0 - min(min(minorGrid.x, minorGrid.y), 1.0);

    vec2 majorGrid = abs(fract(coord / 20.0 - 0.5) - 0.5) / fwidth(coord / 20.0);
    float majorLine = 1.0 - min(min(majorGrid.x, majorGrid.y), 1.0);

    float dist = length(coord);
    float radialFade = 1.0 - smoothstep(32.0, 74.0, dist);

    vec3 col = mix(uGridColor, uMajorColor, majorLine);
    float alpha = (minorLine * 0.14 + majorLine * 0.26) * radialFade;
    if (alpha < 0.004) discard;
    gl_FragColor = vec4(col, alpha);
  }
`;

export const POINT_CLOUD_VERTEX = /* glsl */ `
  uniform float uTime;
  uniform float uPixelRatio;
  uniform float uAlpha;
  uniform float uReducedMotion;
  uniform vec3 uTintOverride;
  uniform float uUseOverride;
  attribute vec3 aColor;
  attribute float aScale;
  attribute float aPhase;
  varying vec3 vColor;
  varying float vTwinkle;

  void main() {
    vec3 pos = position;
    if (uReducedMotion < 0.5) {
      pos.y += sin(uTime * 1.15 + aPhase) * 0.045;
    }
    vec4 mvPosition = modelViewMatrix * vec4(pos, 1.0);
    gl_PointSize = clamp(aScale * uPixelRatio * (135.0 / max(12.0, -mvPosition.z)), 1.2, 11.0);
    vColor = mix(aColor, uTintOverride, uUseOverride);
    vTwinkle = uAlpha * (0.76 + 0.24 * sin(uTime * 1.4 + aPhase));
    gl_Position = projectionMatrix * mvPosition;
  }
`;

export const POINT_CLOUD_FRAGMENT = /* glsl */ `
  varying vec3 vColor;
  varying float vTwinkle;

  void main() {
    float d = length(gl_PointCoord - vec2(0.5));
    if (d > 0.5) discard;
    float soft = smoothstep(0.5, 0.05, d);
    gl_FragColor = vec4(vColor, soft * vTwinkle);
  }
`;
