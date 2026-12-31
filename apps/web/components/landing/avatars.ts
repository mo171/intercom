const slug = (text: string) => text.toLowerCase().replace(/[^a-z0-9]+/g, "-");

/** Pictures drawn once by scripts/draw-landing-avatars.mts. */
export const landingAvatar = {
  agent: (color: string) => `/media/avatars/agent-${slug(color)}-v1.webp`,
  visitor: (seed: string) => `/media/avatars/visitor-${slug(seed)}-v1.webp`,
  member: (name: string) => `/media/avatars/member-${slug(name)}-v1.webp`,
};
