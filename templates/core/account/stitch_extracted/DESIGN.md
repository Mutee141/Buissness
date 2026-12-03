---
name: Luminous Ops
colors:
  surface: '#f8f9fa'
  surface-dim: '#d9dadb'
  surface-bright: '#f8f9fa'
  surface-container-lowest: '#ffffff'
  surface-container-low: '#f3f4f5'
  surface-container: '#edeeef'
  surface-container-high: '#e7e8e9'
  surface-container-highest: '#e1e3e4'
  on-surface: '#191c1d'
  on-surface-variant: '#3e4a40'
  inverse-surface: '#2e3132'
  inverse-on-surface: '#f0f1f2'
  outline: '#6e7a70'
  outline-variant: '#bdcabe'
  surface-tint: '#006d3e'
  primary: '#006d3e'
  on-primary: '#ffffff'
  primary-container: '#86efac'
  on-primary-container: '#006d3e'
  inverse-primary: '#73db9a'
  secondary: '#396477'
  on-secondary: '#ffffff'
  secondary-container: '#bae6fd'
  on-secondary-container: '#3d687c'
  tertiary: '#6e5e0d'
  on-tertiary: '#ffffff'
  tertiary-container: '#f0d97f'
  on-tertiary-container: '#6e5e0e'
  error: '#ba1a1a'
  on-error: '#ffffff'
  error-container: '#ffdad6'
  on-error-container: '#93000a'
  primary-fixed: '#8ff8b4'
  primary-fixed-dim: '#73db9a'
  on-primary-fixed: '#00210f'
  on-primary-fixed-variant: '#00522d'
  secondary-fixed: '#bee9ff'
  secondary-fixed-dim: '#a1cde3'
  on-secondary-fixed: '#001f2a'
  on-secondary-fixed-variant: '#1e4c5f'
  tertiary-fixed: '#f9e287'
  tertiary-fixed-dim: '#dcc66e'
  on-tertiary-fixed: '#221b00'
  on-tertiary-fixed-variant: '#534600'
  background: '#f8f9fa'
  on-background: '#191c1d'
  surface-variant: '#e1e3e4'
typography:
  display-lg:
    fontFamily: Inter
    fontSize: 48px
    fontWeight: '700'
    lineHeight: '1.1'
    letterSpacing: -0.02em
  headline-lg:
    fontFamily: Inter
    fontSize: 32px
    fontWeight: '600'
    lineHeight: '1.2'
    letterSpacing: -0.01em
  headline-lg-mobile:
    fontFamily: Inter
    fontSize: 24px
    fontWeight: '600'
    lineHeight: '1.2'
  headline-md:
    fontFamily: Inter
    fontSize: 24px
    fontWeight: '600'
    lineHeight: '1.3'
  body-lg:
    fontFamily: Inter
    fontSize: 18px
    fontWeight: '400'
    lineHeight: '1.6'
  body-md:
    fontFamily: Inter
    fontSize: 16px
    fontWeight: '400'
    lineHeight: '1.5'
  body-sm:
    fontFamily: Inter
    fontSize: 14px
    fontWeight: '400'
    lineHeight: '1.5'
  label-md:
    fontFamily: Inter
    fontSize: 12px
    fontWeight: '600'
    lineHeight: '1'
    letterSpacing: 0.05em
rounded:
  sm: 0.25rem
  DEFAULT: 0.5rem
  md: 0.75rem
  lg: 1rem
  xl: 1.5rem
  full: 9999px
spacing:
  base: 4px
  xs: 4px
  sm: 8px
  md: 16px
  lg: 24px
  xl: 48px
  gutter: 24px
  margin-edge: 32px
---

## Brand & Style

The design system is engineered for a Business Operations platform that balances high-utility enterprise functionality with a welcoming, sophisticated aesthetic. The personality is **trustworthy, efficient, and sophisticated**, moving away from the cold, clinical nature of traditional ERPs toward a breathable, user-centric SaaS experience.

The design style is **Corporate Modern with a Soft Edge**, leaning heavily into high-quality whitespace, refined typography, and a "light-as-air" interface. It prioritizes clarity and cognitive ease, ensuring that complex data feels manageable and approachable through a spacious layout and a calming color palette.

## Colors

The palette utilizes soft pastels to reduce visual fatigue during long work sessions. 

- **Primary (Mint Green):** Used for primary actions, success states, and growth indicators. It signals health and momentum.
- **Secondary (Sky Blue):** Used for informational accents, secondary call-outs, and calm focus areas.
- **Tertiary (Warm Sand):** Used sparingly for highlighting specific insights, warnings, or as a background for grouped metadata.
- **Backgrounds:** A crisp White (#FFFFFF) is used for cards and primary content areas, while the Light Gray Neutral (#F9FAFB) provides a subtle floor for the layout, creating a sense of depth without heavy borders.

## Typography

The design system utilizes **Inter** exclusively to ensure maximum legibility and a systematic, utilitarian feel. 

- **Hierarchy:** Use `display-lg` for dashboard overviews. `headline-lg` and `md` are reserved for page titles and section headers.
- **Weight:** Use Semi-Bold (600) for headers to maintain a strong presence against the soft pastel accents. Regular (400) is used for all body text to keep the interface feeling light.
- **Labels:** Small labels use a slightly tracked-out uppercase style to differentiate data descriptors from actual data values.

## Layout & Spacing

This design system uses a **Fluid Grid** model to maximize the utility of business data across various screen sizes.

- **Desktop (1440px+):** 12-column grid with 24px gutters and 32px side margins. 
- **Tablet (768px - 1439px):** 8-column grid with 24px gutters.
- **Mobile (Up to 767px):** 4-column grid with 16px gutters and 16px side margins.

Layout components should prioritize the "Z-pattern" for scanning dashboards. Use wide margins and generous vertical padding (at least 48px between major sections) to maintain the "spacious" brand promise.

## Elevation & Depth

Depth is created through **Ambient Shadows** and **Tonal Layering** rather than heavy lines. 

- **Level 0 (Background):** Neutral Light Gray (#F9FAFB).
- **Level 1 (Cards/Surface):** Pure White (#FFFFFF) with a very soft, diffused shadow: `0px 4px 20px rgba(0, 0, 0, 0.04)`.
- **Level 2 (Dropdowns/Modals):** Pure White with a more pronounced shadow to indicate focus: `0px 12px 32px rgba(0, 0, 0, 0.08)`.

Avoid using pure black borders. If a border is necessary for accessibility in form fields, use a very light gray (#E5E7EB).

## Shapes

The shape language is defined by high-radius curves to project a friendly and modern personality.

- **Standard Elements (Buttons, Inputs):** 0.5rem (8px) for precise control.
- **Large Containers (Cards, Modals):** 1.5rem (24px) to create the signature "soft-SaaS" look.
- **Utility Elements (Tags, Badges):** Full pill-shape (999px) to distinguish them from interactive buttons.

## Components

### Buttons
- **Primary:** Background Primary (Mint), Text Dark Gray. High-contrast but soft.
- **Secondary:** Background Sky Blue, Text Dark Gray.
- **Tertiary/Ghost:** Transparent background with a light border on hover.

### Cards
Cards are the primary container for the platform. They must feature a 24px (`rounded-xl`) corner radius and the Level 1 ambient shadow. Content inside cards should have a minimum of 24px internal padding.

### Input Fields
Inputs use a 12px radius. The background should be the Neutral light gray when inactive, turning White with a 2px Sky Blue border on focus.

### Chips & Status Indicators
Status indicators (Active, Pending, Flagged) should use the pastel palette. For example, "Active" uses a Mint Green background with dark green text. All chips are fully rounded (pill-shaped).

### Lists
Data lists should avoid horizontal separators where possible. Use alternating row colors or simply generous vertical spacing (16px between items) to maintain the airy feel.

### Additional Components
- **Progress Bars:** Use thick, 8px heights with fully rounded ends.
- **Metric Tiles:** Large-format numbers using `headline-lg` paired with a small trend icon in the corner.