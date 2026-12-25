import { describe, expect, it } from "vitest";

import tailwindConfig from "../../tailwind.config";
import { breakpoints, colors, radius, spacingUnit, typography } from "./design-tokens";
import { theme } from "./theme";

// WCAG 2.1 relative luminance of a `#rrggbb` color, and the contrast ratio of two colors.
function channel(hex: string, at: number): number {
  const value = Number.parseInt(hex.slice(at, at + 2), 16) / 255;
  return value <= 0.03928 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4;
}

function luminance(hex: string): number {
  return 0.2126 * channel(hex, 1) + 0.7152 * channel(hex, 3) + 0.0722 * channel(hex, 5);
}

function contrast(one: string, other: string): number {
  const [a, b] = [luminance(one), luminance(other)];
  return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
}

// `color` at `opacity` over `background`, rounded to 8 bits per channel as the browser paints it.
function over(color: string, opacity: number, background: string): string {
  const mixed = [1, 3, 5].map((at) => {
    const [front, back] = [color, background].map((hex) =>
      Number.parseInt(hex.slice(at, at + 2), 16),
    );
    return Math.round(opacity * front + (1 - opacity) * back);
  });
  return `#${mixed.map((value) => value.toString(16).padStart(2, "0")).join("")}`;
}

const STATUS_COLORS = ["primary", "secondary", "error", "warning", "info", "success"] as const;

describe("visual base from one tokens file (RF-PLT-15, 07 §1)", () => {
  // WCAG 2.1 AA for normal text is 4.5:1 (07 §1). A status color carries its white text (contained
  // button, chip, filled alert) and is itself the text of an outlined or text button, on both
  // backgrounds; on hover MUI paints that button's background with its `main` at `hoverOpacity`.
  it.each(STATUS_COLORS)(
    "test_RF_PLT_15_%s_reads_at_4_5_to_1_with_its_text_and_on_both_backgrounds_also_on_hover",
    (name) => {
      const { main, contrastText } = theme.palette[name];
      const { default: page, paper } = theme.palette.background;
      const hover = theme.palette.action.hoverOpacity;
      const others = [contrastText, page, paper, over(main, hover, page), over(main, hover, paper)];
      for (const other of others) {
        expect(contrast(main, other), `${name} ${main} with ${other}`).toBeGreaterThanOrEqual(4.5);
      }
    },
  );

  it("test_RF_PLT_15_theme_built_from_design_tokens", () => {
    expect(theme.palette.primary.main).toBe(colors.primary.main);
    expect(theme.palette.secondary.main).toBe(colors.secondary.main);
    expect(theme.palette.error.main).toBe(colors.error.main);
    expect(theme.palette.background.default).toBe(colors.background.default);
    expect(theme.palette.text.primary).toBe(colors.text.primary);
    expect(theme.palette.divider).toBe(colors.divider);
    expect(theme.shape.borderRadius).toBe(radius.md);
    expect(theme.spacing(1)).toBe(`${spacingUnit}px`);
    expect(theme.breakpoints.values).toEqual(breakpoints);
    expect(theme.typography.fontFamily).toBe(typography.fontFamily);
    expect(theme.typography.button.textTransform).toBe("none");
  });

  it("test_RF_PLT_15_tailwind_reads_the_same_tokens_with_prefix_and_no_preflight", () => {
    expect(tailwindConfig.prefix).toBe("tw-");
    expect(tailwindConfig.corePlugins).toEqual({ preflight: false });
    const extend = tailwindConfig.theme?.extend;
    expect(extend?.colors).toMatchObject({
      primary: { DEFAULT: colors.primary.main },
      divider: colors.divider,
    });
    expect(extend?.borderRadius).toMatchObject({ DEFAULT: `${radius.md}px` });
    // Same breakpoints as MUI, so `md:tw-…` and `theme.breakpoints.up("md")` switch together.
    expect(tailwindConfig.theme?.screens).toEqual({
      sm: `${breakpoints.sm}px`,
      md: `${breakpoints.md}px`,
      lg: `${breakpoints.lg}px`,
      xl: `${breakpoints.xl}px`,
    });
  });
});
