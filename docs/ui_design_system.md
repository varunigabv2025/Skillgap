# UI design system

SkillGap uses a quiet slate surface, indigo-violet action color, emerald success state, and amber attention state. Shared CSS custom properties in `frontend/src/styles.css` control surfaces, borders, text, accents, shadows, and radii. The default type stack is Manrope with system sans-serif fallback for headings and DM Sans/Inter/system sans-serif for body text; font downloads are not required.

Cards use consistent rounded corners and subtle shadows. Buttons distinguish primary, secondary, and destructive actions. Status always includes text or an icon, not color alone. Layout breakpoints adapt the sidebar to a mobile drawer and collapse multi-column grids on narrow screens. The theme toggle persists only the non-sensitive preference.

Motion is restrained and CSS honors `prefers-reduced-motion`. Charts and dense roadmap visualizations must retain a readable textual alternative. Focus rings, native form controls, semantic headings, and button labels are part of the shared pattern.
