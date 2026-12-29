/* SPDX-License-Identifier: LGPL-2.1-or-later
 * Copyright 2026 mFat <newmfat@gmail.com> and the gtkghostty contributors
 */
/* Draws the render state of libghostty-vt with GtkSnapshot and Pango.
 *
 * One Pango layout per run of same-styled cells, rebuilt only for dirty rows,
 * glyphs held to the cell grid by letter spacing, wide cells scaled to two
 * cells, box drawing on the grid: this follows tilix2
 * (https://github.com/markuman/tilix2, WTFPL v2), moved from Cairo to
 * GtkSnapshot.
 */

#include "gtk-ghostty-render.h"
#include "gtk-ghostty-terminal-struct.h"
#include "gtk-ghostty-tables.h"

#ifdef G_OS_WIN32
/* Pango on Windows falls back only along its built-in alias lists: "Monospace"
 * has no Korean font, and a named family (Consolas) has no fallback at all,
 * so Hangul, CJK and emoji showed as hex boxes. Every font gets these
 * standard Windows families appended, in order. */
# define FALLBACK_FAMILIES "Malgun Gothic,Microsoft YaHei,Yu Gothic,Segoe UI Emoji,Segoe UI Symbol"
#endif

typedef struct
{
  int x, n;
  GdkRGBA color;
} Span;

typedef struct
{
  int x, n;
  GdkRGBA fg;
  PangoLayout *layout;
  float scale;            /* wide runs: horizontal scale to exactly two cells */
  guint underline : 1;
  guint strike : 1;
  guint overline : 1;
  guint hyperlink : 1;    /* OSC 8: dashed underline */
} Run;

typedef struct
{
  int x;
  gunichar c;
  GdkRGBA fg;
} BoxCell;

typedef struct
{
  GArray *bgs;            /* Span */
  GArray *runs;           /* Run */
  GArray *boxes;          /* BoxCell */
  GPtrArray *chars;       /* char * per column, for the block cursor */
} Row;

static gboolean is_grid_symbol (gunichar c);

/* ------------------------------------------------------------------ rows */

static void
row_free (gpointer data)
{
  Row *row = data;
  for (guint i = 0; i < row->runs->len; i++)
    g_clear_object (&g_array_index (row->runs, Run, i).layout);
  g_array_unref (row->bgs);
  g_array_unref (row->runs);
  g_array_unref (row->boxes);
  g_ptr_array_unref (row->chars);
  g_free (row);
}

static Row *
row_new (void)
{
  Row *row = g_new0 (Row, 1);
  row->bgs = g_array_new (FALSE, FALSE, sizeof (Span));
  row->runs = g_array_new (FALSE, FALSE, sizeof (Run));
  row->boxes = g_array_new (FALSE, FALSE, sizeof (BoxCell));
  row->chars = g_ptr_array_new_with_free_func (g_free);
  return row;
}

static GdkRGBA
rgba (GhosttyColorRgb c)
{
  return (GdkRGBA) { c.r / 255.f, c.g / 255.f, c.b / 255.f, 1.f };
}

static gboolean
rgba_equal (const GdkRGBA *a, const GdkRGBA *b)
{
  return a->red == b->red && a->green == b->green && a->blue == b->blue && a->alpha == b->alpha;
}

/* ------------------------------------------------------------- metrics */

void
gtk_ghostty_render_ensure_metrics (GtkGhosttyTerminal *self)
{
  PangoContext *context;
  PangoLayout *probe;
  PangoRectangle logical;
  int baseline;

  if (self->metrics_valid)
    return;

  for (int bold = 0; bold < 2; bold++)
    for (int italic = 0; italic < 2; italic++)
      {
        PangoFontDescription *desc = pango_font_description_copy (self->font);
        if (self->font_scale != 1.0)
          {
            int size = pango_font_description_get_size (desc);
            int scaled = MAX (PANGO_SCALE, (int) (size * self->font_scale + 0.5));
            if (pango_font_description_get_size_is_absolute (desc))
              pango_font_description_set_absolute_size (desc, scaled);
            else
              pango_font_description_set_size (desc, scaled);
          }
#ifdef FALLBACK_FAMILIES
        const char *family = pango_font_description_get_family (desc);
        if (family != NULL)
          {
            char *families = g_strconcat (family, ",", FALLBACK_FAMILIES, NULL);
            pango_font_description_set_family (desc, families);
            g_free (families);
          }
#endif
        if (bold)
          pango_font_description_set_weight (desc, PANGO_WEIGHT_BOLD);
        if (italic)
          pango_font_description_set_style (desc, PANGO_STYLE_ITALIC);
        g_clear_pointer (&self->fonts[bold][italic], pango_font_description_free);
        self->fonts[bold][italic] = desc;
      }

  context = gtk_widget_get_pango_context (GTK_WIDGET (self));
  probe = pango_layout_new (context);
  pango_layout_set_font_description (probe, self->fonts[0][0]);
  pango_layout_set_text (probe, "M", -1);
  pango_layout_get_extents (probe, NULL, &logical);
  baseline = pango_layout_get_baseline (probe);
  g_object_unref (probe);

  self->cell_width = MAX (1, PANGO_PIXELS_CEIL (logical.width));
  self->cell_height = MAX (1, PANGO_PIXELS_CEIL (logical.height));
  self->ascent = PANGO_PIXELS (baseline);

  /* Stretch every glyph's advance to the cell (tilix2): long runs then stay
   * on the grid instead of drifting by the font's sub-pixel advance. */
  g_clear_pointer (&self->grid_attrs, pango_attr_list_unref);
  self->grid_attrs = pango_attr_list_new ();
  pango_attr_list_insert (self->grid_attrs,
                          pango_attr_letter_spacing_new (self->cell_width * PANGO_SCALE - logical.width));

  g_ptr_array_set_size (self->row_cache, 0);
  self->metrics_valid = TRUE;
}

/* ------------------------------------------------------------- drawing */

static void
add_bg (Row *row, int x, const GdkRGBA *color)
{
  if (row->bgs->len > 0)
    {
      Span *last = &g_array_index (row->bgs, Span, row->bgs->len - 1);
      if (last->x + last->n == x && rgba_equal (&last->color, color))
        {
          last->n++;
          return;
        }
    }
  g_array_append_val (row->bgs, ((Span) { x, 1, *color }));
}

typedef struct
{
  int x, n;
  GdkRGBA fg;
  gboolean bold, italic, wide, underline, strike, overline, hyperlink;
  GString *text;
} PendingRun;

static void
close_run (GtkGhosttyTerminal *self, Row *row, PendingRun *run)
{
  Run out = { 0 };
  PangoLayout *layout;
  if (run->text == NULL)
    return;
  layout = pango_layout_new (gtk_widget_get_pango_context (GTK_WIDGET (self)));
  pango_layout_set_font_description (layout, self->fonts[run->bold][run->italic]);
  pango_layout_set_text (layout, run->text->str, (int) run->text->len);
  if (!run->wide)
    pango_layout_set_attributes (layout, self->grid_attrs);
  out.x = run->x;
  out.n = run->n;
  out.fg = run->fg;
  out.layout = layout;
  out.underline = run->underline;
  out.strike = run->strike;
  out.overline = run->overline;
  out.hyperlink = run->hyperlink;
  if (run->wide)
    {
      int width = 0;
      pango_layout_get_pixel_size (layout, &width, NULL);
      out.scale = (float) (2 * self->cell_width) / MAX (1, width);
    }
  g_array_append_val (row->runs, out);
  g_string_free (run->text, TRUE);
  run->text = NULL;
}

/* The current iterator row -> backgrounds, text runs and grid-drawn cells. */
static Row *
build_row (GtkGhosttyTerminal *self, const GdkRGBA *fg_default, const GdkRGBA *bg_default)
{
  Row *row = row_new ();
  GhosttyRenderStateRowSelection selection = GHOSTTY_INIT_SIZED (GhosttyRenderStateRowSelection);
  int sel_start = -1, sel_end = -1;
  uint8_t text_buf[256];
  PendingRun run = { 0 };
  int x = 0;

  ghostty_render_state_row_get (self->rows, GHOSTTY_RENDER_STATE_ROW_DATA_CELLS, &self->cells);
  if (ghostty_render_state_row_get (self->rows, GHOSTTY_RENDER_STATE_ROW_DATA_SELECTION, &selection)
      == GHOSTTY_SUCCESS)
    {
      sel_start = selection.start_x;
      sel_end = selection.end_x;
    }

  while (ghostty_render_state_row_cells_next (self->cells))
    {
      GhosttyBuffer text = { text_buf, sizeof text_buf, 0 };
      GhosttyColorRgb color;
      GdkRGBA fg = *fg_default, bg;
      gboolean has_bg = FALSE, bold = FALSE, italic = FALSE;
      gboolean underline = FALSE, strike = FALSE, overline = FALSE, invisible = FALSE;
      bool styled = false;
      const char *str = "";
      gsize len = 0;
      char *owned = NULL;

      if (ghostty_render_state_row_cells_get (self->cells, GHOSTTY_RENDER_STATE_ROW_CELLS_DATA_GRAPHEMES_UTF8,
                                              &text) == GHOSTTY_SUCCESS)
        {
          str = (const char *) text_buf;
          len = text.len;
        }
      else
        {
          str = "\xEF\xBF\xBD";  /* cluster over 256 bytes: replacement character */
          len = 3;
        }

      if (ghostty_render_state_row_cells_get (self->cells, GHOSTTY_RENDER_STATE_ROW_CELLS_DATA_BG_COLOR,
                                              &color) == GHOSTTY_SUCCESS)
        {
          bg = rgba (color);
          has_bg = TRUE;
        }
      ghostty_render_state_row_cells_get (self->cells, GHOSTTY_RENDER_STATE_ROW_CELLS_DATA_HAS_STYLING, &styled);
      if (styled)
        {
          GhosttyStyle style;
          ghostty_render_state_row_cells_get (self->cells, GHOSTTY_RENDER_STATE_ROW_CELLS_DATA_STYLE, &style);
          if (ghostty_render_state_row_cells_get (self->cells, GHOSTTY_RENDER_STATE_ROW_CELLS_DATA_FG_COLOR,
                                                  &color) == GHOSTTY_SUCCESS)
            fg = rgba (color);
          bold = (style.flags & GHOSTTY_STYLE_FLAG_BOLD) != 0;
          italic = (style.flags & GHOSTTY_STYLE_FLAG_ITALIC) != 0;
          underline = GHOSTTY_STYLE_UNDERLINE (style) != GHOSTTY_SGR_UNDERLINE_NONE;
          strike = (style.flags & GHOSTTY_STYLE_FLAG_STRIKETHROUGH) != 0;
          overline = (style.flags & GHOSTTY_STYLE_FLAG_OVERLINE) != 0;
          invisible = (style.flags & GHOSTTY_STYLE_FLAG_INVISIBLE) != 0;
          if (style.flags & GHOSTTY_STYLE_FLAG_INVERSE)
            {
              GdkRGBA old_bg = has_bg ? bg : *bg_default;
              bg = fg;
              has_bg = TRUE;
              fg = old_bg;
            }
          if (style.flags & GHOSTTY_STYLE_FLAG_FAINT)
            {
              fg.red *= 0.6f;
              fg.green *= 0.6f;
              fg.blue *= 0.6f;
            }
        }
      if (x >= sel_start && x <= sel_end)
        {
          GdkRGBA old_bg = has_bg ? bg : *bg_default;
          bg = fg;
          has_bg = TRUE;
          fg = old_bg;
        }
      if (invisible)
        len = 0;
      if (has_bg && !rgba_equal (&bg, bg_default))
        add_bg (row, x, &bg);

      owned = g_strndup (str, len);
      g_ptr_array_add (row->chars, owned);

      if (len == 0)
        close_run (self, row, &run);
      else
        {
          gunichar c = g_utf8_get_char_validated (owned, len);
          if (g_utf8_strlen (owned, len) == 1 && is_grid_symbol (c))
            {
              close_run (self, row, &run);
              g_array_append_val (row->boxes, ((BoxCell) { x, c, fg }));
            }
          else
            {
              GhosttyCell raw = 0;
              GhosttyCellWide wide = GHOSTTY_CELL_WIDE_NARROW;
              bool linked = false;
              gboolean is_wide, hyperlink;
              ghostty_render_state_row_cells_get (self->cells, GHOSTTY_RENDER_STATE_ROW_CELLS_DATA_RAW, &raw);
              ghostty_cell_get (raw, GHOSTTY_CELL_DATA_WIDE, &wide);
              ghostty_cell_get (raw, GHOSTTY_CELL_DATA_HAS_HYPERLINK, &linked);
              is_wide = wide == GHOSTTY_CELL_WIDE_WIDE;
              hyperlink = linked;
              /* Wide cells (CJK, emoji) get a run of their own, never merged. */
              if (run.text != NULL && !is_wide && !run.wide && run.x + run.n == x
                  && rgba_equal (&run.fg, &fg) && run.bold == bold && run.italic == italic
                  && run.underline == underline && run.strike == strike && run.overline == overline
                  && run.hyperlink == hyperlink)
                {
                  g_string_append_len (run.text, owned, len);
                  run.n++;
                }
              else
                {
                  close_run (self, row, &run);
                  run = (PendingRun) { x, is_wide ? 2 : 1, fg, bold, italic, is_wide,
                                       underline, strike, overline, hyperlink, g_string_new_len (owned, len) };
                }
            }
        }
      x++;
    }
  close_run (self, row, &run);
  return row;
}

static void
append_rect (GtkSnapshot *snapshot, const GdkRGBA *color, double x, double y, double w, double h)
{
  if (w <= 0 || h <= 0)
    return;
  gtk_snapshot_append_color (snapshot, color, &GRAPHENE_RECT_INIT ((float) x, (float) y, (float) w, (float) h));
}

/* A dashed one-pixel line, dashes aligned to the grid so neighbours join. */
static void
append_dashes (GtkSnapshot *snapshot, const GdkRGBA *color, float x, float y, float w)
{
  const float dash = 3, gap = 2;
  float start = (float) (((int) x / 5) * 5);  /* x >= 0; one dash + gap */
  for (float at = start; at < x + w; at += dash + gap)
    {
      float from = MAX (at, x), to = MIN (at + dash, x + w);
      append_rect (snapshot, color, from, y, to - from, 1);
    }
}

static void
draw_box (GtkSnapshot *snapshot, const GtkGhosttyBoxGlyph *glyph, const GdkRGBA *color,
          int x, int y, int w, int h)
{
  if (glyph->kind == GTK_GHOSTTY_BOX_SHADE)
    {
      GdkRGBA shaded = *color;
      shaded.alpha *= glyph->shade;
      append_rect (snapshot, &shaded, x, y, w, h);
    }
  else if (glyph->kind == GTK_GHOSTTY_BOX_RECTS)
    {
      for (int i = 0; i < glyph->n_rects; i++)
        {
          const float *r = glyph->rects[i];
          int x1 = x + (int) (r[0] * (float) w + 0.5f), y1 = y + (int) (r[1] * (float) h + 0.5f);
          int x2 = x + (int) ((r[0] + r[2]) * (float) w + 0.5f), y2 = y + (int) ((r[1] + r[3]) * (float) h + 0.5f);
          append_rect (snapshot, color, x1, y1, x2 - x1, y2 - y1);
        }
    }
  else
    {
      int light = MAX (1, h / 16);
      int cx = x + w / 2, cy = y + h / 2;  /* lines run through these pixels */
      if (glyph->arc)
        {
          /* ╭╮╯╰: a quarter curve from the vertical edge to the horizontal one. */
          float px = (float) cx + (float) (light % 2) / 2.f, py = (float) cy + (float) (light % 2) / 2.f;
          GskPathBuilder *builder = gsk_path_builder_new ();
          GskStroke *stroke = gsk_stroke_new ((float) light);
          GskPath *path;
          gsk_path_builder_move_to (builder, px, (float) (glyph->arms[3] ? y + h : y));
          gsk_path_builder_cubic_to (builder, px, py, px, py, (float) (glyph->arms[1] ? x + w : x), py);
          path = gsk_path_builder_free_to_path (builder);
          gtk_snapshot_append_stroke (snapshot, path, stroke, color);
          gsk_path_unref (path);
          gsk_stroke_free (stroke);
          return;
        }
      for (int arm = 0; arm < 4; arm++)
        {
          int weight = glyph->arms[arm], t, a;
          if (weight == 0)
            continue;
          t = weight == 1 ? light : 2 * light + 1;
          a = t / 2;
          switch (arm)
            {
            case 0: append_rect (snapshot, color, x, cy - a, cx - x + t - a, t); break;
            case 1: append_rect (snapshot, color, cx - a, cy - a, x + w - cx + a, t); break;
            case 2: append_rect (snapshot, color, cx - a, y, t, cy - y + t - a); break;
            default: append_rect (snapshot, color, cx - a, cy - a, t, y + h - cy + a); break;
            }
        }
    }
}

/* ----------------------------------------------------- grid symbols */

/* Characters drawn on the cell grid instead of by the font, so neighbours
 * join without gaps whatever font is installed: box drawing and block
 * elements (the generated tables), Powerline separators, braille and
 * sextants. */

static gboolean
is_braille (gunichar c)
{
  return c >= 0x2800 && c <= 0x28FF;
}

static gboolean
is_sextant (gunichar c)
{
  return c >= 0x1FB00 && c <= 0x1FB3B;
}

static gboolean
is_powerline (gunichar c)
{
  return c >= 0xE0B0 && c <= 0xE0BF;
}

static gboolean
is_grid_symbol (gunichar c)
{
  return gtk_ghostty_box_glyph (c) != NULL || is_braille (c) || is_sextant (c) || is_powerline (c);
}

static void
fill_path (GtkSnapshot *snapshot, GskPathBuilder *builder, const GdkRGBA *color)
{
  GskPath *path = gsk_path_builder_free_to_path (builder);
  gtk_snapshot_append_fill (snapshot, path, GSK_FILL_RULE_WINDING, color);
  gsk_path_unref (path);
}

static void
stroke_path (GtkSnapshot *snapshot, GskPathBuilder *builder, const GdkRGBA *color, float width)
{
  GskPath *path = gsk_path_builder_free_to_path (builder);
  GskStroke *stroke = gsk_stroke_new (width);
  gtk_snapshot_append_stroke (snapshot, path, stroke, color);
  gsk_stroke_free (stroke);
  gsk_path_unref (path);
}

/* Braille: dots 1-3 and 7 down the left column, 4-6 and 8 down the right. */
static void
draw_braille (GtkSnapshot *snapshot, gunichar c, const GdkRGBA *color, int x, int y, int w, int h)
{
  static const int column[8] = { 0, 0, 0, 1, 1, 1, 0, 1 };
  static const int row[8] = { 0, 1, 2, 0, 1, 2, 3, 3 };
  guint bits = c - 0x2800;
  float dot = MAX (1.f, MIN (w / 4.f, h / 8.f));
  for (int i = 0; i < 8; i++)
    if (bits & (1u << i))
      {
        float cx = x + w * (column[i] ? 0.72f : 0.28f);
        float cy = y + h * (0.125f + row[i] * 0.25f);
        GskPathBuilder *builder = gsk_path_builder_new ();
        gsk_path_builder_add_circle (builder, &GRAPHENE_POINT_INIT (cx, cy), dot / 2 + 0.25f);
        fill_path (snapshot, builder, color);
      }
}

/* Sextants: 2x3 blocks. U+1FB00.. enumerate the patterns 1..62 without the
 * two that are the left and right half blocks (21 and 42). */
static void
draw_sextant (GtkSnapshot *snapshot, gunichar c, const GdkRGBA *color, int x, int y, int w, int h)
{
  guint pattern = c - 0x1FB00 + 1;
  if (pattern >= 21)
    pattern++;
  if (pattern >= 42)
    pattern++;
  for (int i = 0; i < 6; i++)
    if (pattern & (1u << i))
      {
        int col = i % 2, rw = i / 2;
        int x1 = x + (col ? w / 2 : 0), x2 = x + (col ? w : w / 2);
        int y1 = y + (rw * h + 1) / 3, y2 = y + ((rw + 1) * h + 1) / 3;
        append_rect (snapshot, color, x1, y1, x2 - x1, y2 - y1);
      }
}

/* Powerline separators: solid and thin triangles, half circles and slants. */
static void
draw_powerline (GtkSnapshot *snapshot, gunichar c, const GdkRGBA *color, int x, int y, int w, int h)
{
  GskPathBuilder *b = gsk_path_builder_new ();
  float l = (float) x, r = (float) (x + w), t = (float) y, bo = (float) (y + h), m = y + h / 2.f;
  float thin = MAX (1.f, h / 16.f);
  gboolean solid = (c - 0xE0B0) % 2 == 0;
  switch (c)
    {
    case 0xE0B0: case 0xE0B1:  /* right-pointing triangle */
      gsk_path_builder_move_to (b, l, t);
      gsk_path_builder_line_to (b, r, m);
      gsk_path_builder_line_to (b, l, bo);
      break;
    case 0xE0B2: case 0xE0B3:  /* left-pointing triangle */
      gsk_path_builder_move_to (b, r, t);
      gsk_path_builder_line_to (b, l, m);
      gsk_path_builder_line_to (b, r, bo);
      break;
    case 0xE0B4: case 0xE0B5:  /* right half circle */
      gsk_path_builder_move_to (b, l, t);
      gsk_path_builder_cubic_to (b, r, t, r, bo, l, bo);
      break;
    case 0xE0B6: case 0xE0B7:  /* left half circle */
      gsk_path_builder_move_to (b, r, t);
      gsk_path_builder_cubic_to (b, l, t, l, bo, r, bo);
      break;
    case 0xE0B8: case 0xE0B9:  /* lower-left triangle / backslash */
      gsk_path_builder_move_to (b, l, t);
      gsk_path_builder_line_to (b, r, bo);
      if (solid)
        gsk_path_builder_line_to (b, l, bo);
      break;
    case 0xE0BA: case 0xE0BB:  /* lower-right triangle / slash */
      gsk_path_builder_move_to (b, r, t);
      gsk_path_builder_line_to (b, l, bo);
      if (solid)
        gsk_path_builder_line_to (b, r, bo);
      break;
    case 0xE0BC: case 0xE0BD:  /* upper-left triangle / slash */
      gsk_path_builder_move_to (b, l, bo);
      gsk_path_builder_line_to (b, r, t);
      if (solid)
        gsk_path_builder_line_to (b, l, t);
      break;
    default:  /* 0xE0BE, 0xE0BF: upper-right triangle / backslash */
      gsk_path_builder_move_to (b, l, t);
      gsk_path_builder_line_to (b, r, bo);
      if (solid)
        gsk_path_builder_line_to (b, r, t);
      break;
    }
  if (solid)
    {
      gsk_path_builder_close (b);
      fill_path (snapshot, b, color);
    }
  else
    stroke_path (snapshot, b, color, thin);
}

static void
draw_symbol (GtkSnapshot *snapshot, gunichar c, const GdkRGBA *color, int x, int y, int w, int h)
{
  const GtkGhosttyBoxGlyph *glyph = gtk_ghostty_box_glyph (c);
  if (glyph != NULL)
    draw_box (snapshot, glyph, color, x, y, w, h);
  else if (is_braille (c))
    draw_braille (snapshot, c, color, x, y, w, h);
  else if (is_sextant (c))
    draw_sextant (snapshot, c, color, x, y, w, h);
  else if (is_powerline (c))
    draw_powerline (snapshot, c, color, x, y, w, h);
}

static void
draw_layout (GtkSnapshot *snapshot, PangoLayout *layout, const GdkRGBA *color, double x, double y, float scale)
{
  gtk_snapshot_save (snapshot);
  gtk_snapshot_translate (snapshot, &GRAPHENE_POINT_INIT ((float) x, (float) y));
  if (scale > 0)
    gtk_snapshot_scale (snapshot, scale, 1);
  gtk_snapshot_append_layout (snapshot, layout, color);
  gtk_snapshot_restore (snapshot);
}

/* ------------------------------------------------------------- preedit */

/* The composition an input method is showing, laid out as cells from the
 * terminal cursor: grapheme widths from libghostty (the same rules the
 * terminal applies when the text is committed), wrapped at the right edge,
 * shifted up when it would leave the bottom, and hidden while the cursor
 * is scrolled out of view. The layout follows Kwi's PreeditLayout design
 * (see NOTICE). */

typedef struct
{
  int x, y, width;
  int byte_start, byte_end;     /* into self->preedit */
} PreeditCell;

typedef struct
{
  GdkRGBA fg, bg;
  gboolean bold;
  PangoUnderline underline;
} PreeditStyle;

static PreeditStyle
preedit_style (GtkGhosttyTerminal *self, int start, int end, const GdkRGBA *fg, const GdkRGBA *bg)
{
  PreeditStyle style = { *fg, *bg, FALSE, PANGO_UNDERLINE_SINGLE };
  GSList *attributes;
  if (self->preedit_attrs == NULL)
    return style;
  attributes = pango_attr_list_get_attributes (self->preedit_attrs);
  for (GSList *l = attributes; l != NULL; l = l->next)
    {
      PangoAttribute *attr = l->data;
      if ((int) attr->start_index >= end || (int) attr->end_index <= start)
        continue;
      switch (attr->klass->type)
        {
        case PANGO_ATTR_UNDERLINE:
          style.underline = (PangoUnderline) ((PangoAttrInt *) attr)->value;
          break;
        case PANGO_ATTR_FOREGROUND:
          {
            PangoColor c = ((PangoAttrColor *) attr)->color;
            style.fg = (GdkRGBA) { c.red / 65535.f, c.green / 65535.f, c.blue / 65535.f, 1.f };
          }
          break;
        case PANGO_ATTR_BACKGROUND:
          {
            PangoColor c = ((PangoAttrColor *) attr)->color;
            style.bg = (GdkRGBA) { c.red / 65535.f, c.green / 65535.f, c.blue / 65535.f, 1.f };
          }
          break;
        case PANGO_ATTR_WEIGHT:
          style.bold = ((PangoAttrInt *) attr)->value >= PANGO_WEIGHT_BOLD;
          break;
        default:
          break;
        }
    }
  g_slist_free_full (attributes, (GDestroyNotify) pango_attribute_destroy);
  return style;
}

/* Lays the preedit out from cursor (x, y); returns the cells and sets the
 * caret. NULL when there is nothing to draw. */
static GArray *
layout_preedit (GtkGhosttyTerminal *self, int cursor_x, int cursor_y, int *caret_x, int *caret_y)
{
  GArray *cells;
  gunichar *cps;
  glong n = 0;
  const char *p;
  int x = cursor_x, y = cursor_y, last_row, shift, columns = (int) self->columns, rows = (int) self->n_rows;

  *caret_x = cursor_x;
  *caret_y = cursor_y;
  if (self->preedit == NULL || self->preedit[0] == '\0' || columns <= 0)
    return NULL;
  cps = g_utf8_to_ucs4_fast (self->preedit, -1, &n);
  cells = g_array_new (FALSE, FALSE, sizeof (PreeditCell));
  p = self->preedit;
  for (glong i = 0; i < n;)
    {
      uint8_t ghostty_width = 1;
      size_t count = ghostty_unicode_grapheme_width ((const uint32_t *) cps + i, (size_t) (n - i), &ghostty_width);
      PreeditCell cell;
      const char *end = p;
      if (count == 0)
        count = 1;
      for (size_t k = 0; k < count; k++)
        end = g_utf8_next_char (end);
      /* An isolated combining mark still gets a cell; one column clips wide clusters. */
      cell.width = CLAMP ((int) ghostty_width, 1, MIN (2, columns));
      if (x + cell.width > columns)
        {
          x = 0;
          y++;
        }
      /* An IM caret inside a cluster snaps to the cluster. */
      if (self->preedit_cursor >= i && self->preedit_cursor < i + (glong) count)
        {
          *caret_x = x;
          *caret_y = y;
        }
      cell.x = x;
      cell.y = y;
      cell.byte_start = (int) (p - self->preedit);
      cell.byte_end = (int) (end - self->preedit);
      g_array_append_val (cells, cell);
      x += cell.width;
      p = end;
      i += (glong) count;
    }
  if (self->preedit_cursor >= n)
    {
      *caret_x = MIN (x, columns - 1);
      *caret_y = y;
    }
  g_free (cps);

  last_row = MAX (*caret_y, cells->len > 0 ? g_array_index (cells, PreeditCell, cells->len - 1).y : 0);
  shift = MIN (*caret_y, MAX (0, last_row - rows + 1));
  *caret_y -= shift;
  for (guint i = 0; i < cells->len;)
    {
      PreeditCell *cell = &g_array_index (cells, PreeditCell, i);
      cell->y -= shift;
      if (cell->y < 0 || cell->y >= rows)
        g_array_remove_index (cells, i);
      else
        i++;
    }
  return cells;
}

static void
tell_im_location (GtkGhosttyTerminal *self, int x, int y)
{
  GdkRectangle rect = { (int) self->padding_x + x * self->cell_width, (int) self->padding_y + y * self->cell_height,
                        self->cell_width, self->cell_height };
  if (rect.x == self->im_location.x && rect.y == self->im_location.y
      && rect.width == self->im_location.width && rect.height == self->im_location.height)
    return;
  self->im_location = rect;
  gtk_im_context_set_cursor_location (self->im, &rect);
}

/* Draws the composition; FALSE when there is none (the normal cursor shows). */
static gboolean
draw_preedit (GtkGhosttyTerminal *self, GtkSnapshot *snapshot, const GdkRGBA *fg, const GdkRGBA *bg)
{
  GhosttyRenderStateCursor cursor = GHOSTTY_INIT_SIZED (GhosttyRenderStateCursor);
  GArray *cells;
  int caret_x, caret_y, cw = self->cell_width, ch = self->cell_height;
  GdkRGBA caret_color = *fg;

  if (ghostty_render_state_get (self->render_state, GHOSTTY_RENDER_STATE_DATA_CURSOR, &cursor) != GHOSTTY_SUCCESS
      || !cursor.viewport_has_value)
    return self->preedit != NULL && self->preedit[0] != '\0';  /* no anchor while scrolled back */
  tell_im_location (self, cursor.viewport_x, cursor.viewport_y);
  cells = layout_preedit (self, cursor.viewport_x, cursor.viewport_y, &caret_x, &caret_y);
  if (cells == NULL)
    return FALSE;
  for (guint i = 0; i < cells->len; i++)
    {
      PreeditCell *cell = &g_array_index (cells, PreeditCell, i);
      PreeditStyle style = preedit_style (self, cell->byte_start, cell->byte_end, fg, bg);
      PangoLayout *layout = pango_layout_new (gtk_widget_get_pango_context (GTK_WIDGET (self)));
      double left = (double) cell->x * cw, top = (double) cell->y * ch;
      float scale = 0;
      append_rect (snapshot, &style.bg, left, top, cell->width * cw, ch);
      pango_layout_set_font_description (layout, self->fonts[style.bold][0]);
      pango_layout_set_text (layout, self->preedit + cell->byte_start, cell->byte_end - cell->byte_start);
      if (cell->width == 2)
        {
          int width = 0;
          pango_layout_get_pixel_size (layout, &width, NULL);
          scale = (float) (2 * cw) / MAX (1, width);
        }
      draw_layout (snapshot, layout, &style.fg, left, top, scale);
      g_object_unref (layout);
      if (style.underline != PANGO_UNDERLINE_NONE)
        append_rect (snapshot, &style.fg, left, top + ch - 2, cell->width * cw, 1);
      if (cell->x == caret_x && cell->y == caret_y)
        caret_color = style.fg;
    }
  g_array_unref (cells);
  append_rect (snapshot, &caret_color, (double) caret_x * cw, (double) caret_y * ch, 2, ch);
  tell_im_location (self, caret_x, caret_y);
  return TRUE;
}

/* ------------------------------------------------------------- blinking */

/* The cursor blinks when the terminal says so (the default set with
 * gtk_ghostty_terminal_set_cursor_blink(), a program's DECSCUSR, mode 12),
 * at GTK's gtk-cursor-blink-time, only while focused, and stops after
 * gtk-cursor-blink-timeout seconds without input or output, like GTK's text
 * widgets. Input and output show it solid again. */

static gboolean
cursor_wants_blink (GtkGhosttyTerminal *self)
{
  bool blinking = false;
  GtkSettings *settings = gtk_widget_get_settings (GTK_WIDGET (self));
  gboolean enabled = TRUE;
  if (!self->focused)
    return FALSE;
  g_object_get (settings, "gtk-cursor-blink", &enabled, NULL);
  if (!enabled)
    return FALSE;
  return ghostty_render_state_get (self->render_state, GHOSTTY_RENDER_STATE_DATA_CURSOR_BLINKING, &blinking)
           == GHOSTTY_SUCCESS && blinking;
}

static gboolean
on_blink (gpointer data)
{
  GtkGhosttyTerminal *self = data;
  GtkSettings *settings = gtk_widget_get_settings (GTK_WIDGET (self));
  int timeout_s = 10;
  g_object_get (settings, "gtk-cursor-blink-timeout", &timeout_s, NULL);
  if (!cursor_wants_blink (self)
      || (timeout_s > 0 && g_get_monotonic_time () - self->blink_since > (gint64) timeout_s * G_USEC_PER_SEC))
    {
      self->blink_off = FALSE;
      self->blink_source = 0;
      gtk_widget_queue_draw (GTK_WIDGET (self));
      return G_SOURCE_REMOVE;
    }
  self->blink_off = !self->blink_off;
  gtk_widget_queue_draw (GTK_WIDGET (self));
  return G_SOURCE_CONTINUE;
}

/* Show the cursor solid now and (re)start blinking if it should. */
void
gtk_ghostty_render_restart_blink (GtkGhosttyTerminal *self)
{
  GtkSettings *settings = gtk_widget_get_settings (GTK_WIDGET (self));
  int period_ms = 1200;
  g_clear_handle_id (&self->blink_source, g_source_remove);
  self->blink_off = FALSE;
  self->blink_since = g_get_monotonic_time ();
  if (!cursor_wants_blink (self))
    return;
  g_object_get (settings, "gtk-cursor-blink-time", &period_ms, NULL);
  self->blink_source = g_timeout_add (MAX (100, period_ms / 2), on_blink, self);
}

static void
draw_cursor (GtkGhosttyTerminal *self, GtkSnapshot *snapshot, const GhosttyRenderStateColors *colors,
             const GdkRGBA *fg_default, const GdkRGBA *bg_default)
{
  GhosttyRenderStateCursor cursor = GHOSTTY_INIT_SIZED (GhosttyRenderStateCursor);
  GdkRGBA color;
  int cw = self->cell_width, ch = self->cell_height, x, y;

  if (ghostty_render_state_get (self->render_state, GHOSTTY_RENDER_STATE_DATA_CURSOR, &cursor) != GHOSTTY_SUCCESS
      || !cursor.visible || !cursor.viewport_has_value)
    return;
  if (self->blink_off)
    return;
  /* Start blinking when the terminal turned it on (DECSCUSR, mode 12). */
  if (self->blink_source == 0 && cursor_wants_blink (self))
    gtk_ghostty_render_restart_blink (self);
  x = cursor.viewport_x - (cursor.wide_tail ? 1 : 0);
  y = cursor.viewport_y;
  if ((guint) y >= self->row_cache->len)
    return;
  color = colors->cursor_has_value ? rgba (colors->cursor) : *fg_default;

  if (cursor.visual_style == GHOSTTY_CURSOR_STYLE_BAR)
    append_rect (snapshot, &color, x * cw, y * ch, 2, ch);
  else if (cursor.visual_style == GHOSTTY_CURSOR_STYLE_UNDERLINE)
    append_rect (snapshot, &color, x * cw, (y + 1) * ch - 2, cw, 2);
  else if (cursor.visual_style == GHOSTTY_CURSOR_STYLE_BLOCK_HOLLOW || !self->focused)
    {
      append_rect (snapshot, &color, x * cw, y * ch, cw, 1);
      append_rect (snapshot, &color, x * cw, (y + 1) * ch - 1, cw, 1);
      append_rect (snapshot, &color, x * cw, y * ch, 1, ch);
      append_rect (snapshot, &color, (x + 1) * cw - 1, y * ch, 1, ch);
    }
  else
    {
      /* Block: fill the cell, then the character on top in the background colour. */
      Row *row = g_ptr_array_index (self->row_cache, y);
      append_rect (snapshot, &color, x * cw, y * ch, cw, ch);
      if ((guint) x < row->chars->len)
        {
          const char *text = g_ptr_array_index (row->chars, x);
          gunichar symbol = text[0] ? g_utf8_get_char (text) : 0;
          if (symbol != 0 && is_grid_symbol (symbol))
            draw_symbol (snapshot, symbol, bg_default, x * cw, y * ch, cw, ch);
          else if (text[0])
            {
              PangoLayout *layout = pango_layout_new (gtk_widget_get_pango_context (GTK_WIDGET (self)));
              pango_layout_set_font_description (layout, self->fonts[0][0]);
              pango_layout_set_text (layout, text, -1);
              draw_layout (snapshot, layout, bg_default, x * cw, y * ch, 0);
              g_object_unref (layout);
            }
        }
    }
}

/* ------------------------------------------------------------- images */

/* Kitty graphics: libghostty-vt parses the protocol, keeps the images and
 * says where they are on screen (the render state's image list); here they
 * become textures and are drawn in their layers. */

typedef struct {
  guint32 image_id;
  guint64 generation;
  GhosttyImageLayer layer;
  gint32 z, column, row;
  guint32 offset_x, offset_y, width, height, source_x, source_y, source_width, source_height;
} ImagePlacement;

typedef struct {
  guint64 generation;
  GdkTexture *texture;
} CachedImage;

static void
cached_image_free (gpointer data)
{
  CachedImage *cached = data;
  g_clear_object (&cached->texture);
  g_free (cached);
}

/* libghostty-vt asks the embedder to decode PNG (the Kitty protocol's
 * f=100, which most image tools send): GTK does, and hands back RGBA in a
 * buffer from the library's allocator, which then owns it. */
bool
gtk_ghostty_render_decode_png (void *userdata, const GhosttyAllocator *allocator, const uint8_t *data, size_t length,
                               GhosttySysImage *out)
{
  /* Freed by hand: g_autoptr needs GCC or Clang, and MSVC builds this too. */
  GBytes *bytes = g_bytes_new_static (data, length);
  GdkTexture *texture = gdk_texture_new_from_bytes (bytes, NULL);
  GdkTextureDownloader *downloader;
  gsize width, height, size;
  uint8_t *pixels = NULL;

  g_bytes_unref (bytes);
  if (texture == NULL)
    return false;
  width = (gsize) gdk_texture_get_width (texture);
  height = (gsize) gdk_texture_get_height (texture);
  size = width * height * 4;
  if (width > 0 && height > 0 && width * height <= 64u * 1024 * 1024)
    pixels = ghostty_alloc (allocator, size);
  if (pixels == NULL)
    {
      g_object_unref (texture);
      return false;
    }
  downloader = gdk_texture_downloader_new (texture);
  gdk_texture_downloader_set_format (downloader, GDK_MEMORY_R8G8B8A8);   /* straight alpha, as the library wants */
  gdk_texture_downloader_download_into (downloader, pixels, width * 4);
  gdk_texture_downloader_free (downloader);
  g_object_unref (texture);
  out->width = (uint32_t) width;
  out->height = (uint32_t) height;
  out->data = pixels;
  out->data_len = size;
  return true;
}

static GhosttyKittyGraphics
kitty_graphics (GtkGhosttyTerminal *self)
{
  GhosttyKittyGraphics graphics = NULL;
  ghostty_terminal_get (self->terminal, GHOSTTY_TERMINAL_DATA_KITTY_GRAPHICS, &graphics);
  return graphics;
}

/* The image as a texture: made again only when its pixels changed. */
static GdkTexture *
image_texture (GtkGhosttyTerminal *self, guint32 id, guint64 generation)
{
  CachedImage *cached = g_hash_table_lookup (self->textures, GUINT_TO_POINTER (id));
  GhosttyKittyGraphics graphics;
  GhosttyKittyGraphicsImage image;
  uint32_t width = 0, height = 0;
  GhosttyKittyImageFormat format = GHOSTTY_KITTY_IMAGE_FORMAT_RGBA;
  GhosttyString pixels = { 0 };
  const GhosttyKittyGraphicsImageData keys[] = {
    GHOSTTY_KITTY_GRAPHICS_IMAGE_DATA_WIDTH, GHOSTTY_KITTY_GRAPHICS_IMAGE_DATA_HEIGHT,
    GHOSTTY_KITTY_GRAPHICS_IMAGE_DATA_FORMAT, GHOSTTY_KITTY_GRAPHICS_IMAGE_DATA_PIXELS,
  };
  void *values[] = { &width, &height, &format, &pixels };
  GBytes *bytes;
  gsize channels;
  GdkMemoryFormat memory_format;

  if (cached != NULL && cached->generation == generation)
    return cached->texture;
  graphics = kitty_graphics (self);
  image = graphics != NULL ? ghostty_kitty_graphics_image (graphics, id) : NULL;
  if (image == NULL
      || ghostty_kitty_graphics_image_get_multi (image, G_N_ELEMENTS (keys), keys, values, NULL) != GHOSTTY_SUCCESS
      || width == 0 || height == 0 || (guint64) width * height > 64u * 1024 * 1024)
    return NULL;
  channels = format == GHOSTTY_KITTY_IMAGE_FORMAT_RGB ? 3
             : format == GHOSTTY_KITTY_IMAGE_FORMAT_RGBA ? 4
             : format == GHOSTTY_KITTY_IMAGE_FORMAT_GRAY_ALPHA ? 2
             : format == GHOSTTY_KITTY_IMAGE_FORMAT_GRAY ? 1 : 0;
  if (channels == 0 || (guint64) width * height * channels != pixels.len)
    return NULL;
  if (channels >= 3)
    {
      /* The pixels are borrowed until the terminal changes: copied. */
      bytes = g_bytes_new (pixels.ptr, pixels.len);
      memory_format = channels == 4 ? GDK_MEMORY_R8G8B8A8 : GDK_MEMORY_R8G8B8;
    }
  else
    {
      /* Gray (and alpha) to RGBA. */
      guint8 *rgba = g_malloc ((gsize) width * height * 4);
      for (gsize i = 0; i < (gsize) width * height; i++)
        {
          const guint8 *source = pixels.ptr + i * channels;
          rgba[i * 4] = rgba[i * 4 + 1] = rgba[i * 4 + 2] = source[0];
          rgba[i * 4 + 3] = channels == 2 ? source[1] : 255;
        }
      bytes = g_bytes_new_take (rgba, (gsize) width * height * 4);
      channels = 4;
      memory_format = GDK_MEMORY_R8G8B8A8;
    }
  if (cached == NULL)
    {
      cached = g_new0 (CachedImage, 1);
      g_hash_table_insert (self->textures, GUINT_TO_POINTER (id), cached);
    }
  g_clear_object (&cached->texture);
  cached->texture = gdk_memory_texture_new ((int) width, (int) height, memory_format, bytes, width * channels);
  g_bytes_unref (bytes);
  cached->generation = generation;
  return cached->texture;
}

static gint
by_z (gconstpointer a, gconstpointer b)
{
  const ImagePlacement *pa = a, *pb = b;
  return pa->z < pb->z ? -1 : pa->z > pb->z;
}

/* The placements on screen, from the render state just updated; textures
 * of images no longer shown are let go. */
static void
gather_images (GtkGhosttyTerminal *self)
{
  GHashTableIter iter;
  gpointer key;

  g_array_set_size (self->placements, 0);
  /* No iterator (a libghostty-vt built without Kitty graphics): no images. */
  if (self->images != NULL
      && ghostty_render_state_get (self->render_state, GHOSTTY_RENDER_STATE_DATA_IMAGE_ITERATOR, &self->images)
         == GHOSTTY_SUCCESS)
    while (ghostty_render_state_image_iterator_next (self->images))
      {
        ImagePlacement placement = { 0 };
        GhosttyImageLayer layer = GHOSTTY_IMAGE_LAYER_ABOVE_TEXT;
        GhosttyImageProtocol protocol = GHOSTTY_IMAGE_PROTOCOL_KITTY;
        const GhosttyRenderStateImageData keys[] = {
          GHOSTTY_RENDER_STATE_IMAGE_DATA_PROTOCOL, GHOSTTY_RENDER_STATE_IMAGE_DATA_IMAGE_ID,
          GHOSTTY_RENDER_STATE_IMAGE_DATA_IMAGE_GENERATION, GHOSTTY_RENDER_STATE_IMAGE_DATA_LAYER,
          GHOSTTY_RENDER_STATE_IMAGE_DATA_Z, GHOSTTY_RENDER_STATE_IMAGE_DATA_VIEWPORT_COL,
          GHOSTTY_RENDER_STATE_IMAGE_DATA_VIEWPORT_ROW, GHOSTTY_RENDER_STATE_IMAGE_DATA_CELL_OFFSET_X,
          GHOSTTY_RENDER_STATE_IMAGE_DATA_CELL_OFFSET_Y, GHOSTTY_RENDER_STATE_IMAGE_DATA_PIXEL_WIDTH,
          GHOSTTY_RENDER_STATE_IMAGE_DATA_PIXEL_HEIGHT, GHOSTTY_RENDER_STATE_IMAGE_DATA_SOURCE_X,
          GHOSTTY_RENDER_STATE_IMAGE_DATA_SOURCE_Y, GHOSTTY_RENDER_STATE_IMAGE_DATA_SOURCE_WIDTH,
          GHOSTTY_RENDER_STATE_IMAGE_DATA_SOURCE_HEIGHT,
        };
        void *values[] = {
          &protocol, &placement.image_id, &placement.generation, &layer, &placement.z, &placement.column,
          &placement.row, &placement.offset_x, &placement.offset_y, &placement.width, &placement.height,
          &placement.source_x, &placement.source_y, &placement.source_width, &placement.source_height,
        };
        if (ghostty_render_state_image_get_multi (self->images, G_N_ELEMENTS (keys), keys, values, NULL)
              != GHOSTTY_SUCCESS
            || protocol != GHOSTTY_IMAGE_PROTOCOL_KITTY || placement.width == 0 || placement.height == 0)
          continue;
        placement.layer = layer;
        g_array_append_val (self->placements, placement);
      }
  g_array_sort (self->placements, by_z);
  g_hash_table_iter_init (&iter, self->textures);
  while (g_hash_table_iter_next (&iter, &key, NULL))
    {
      gboolean shown = FALSE;
      for (guint i = 0; i < self->placements->len && !shown; i++)
        shown = g_array_index (self->placements, ImagePlacement, i).image_id == GPOINTER_TO_UINT (key);
      if (!shown)
        g_hash_table_iter_remove (&iter);
    }
}

/* The images of @layer, in z order, cut to the grid. */
static void
draw_images (GtkGhosttyTerminal *self, GtkSnapshot *snapshot, GhosttyImageLayer layer, int cw, int ch)
{
  gboolean clipped = FALSE;

  for (guint i = 0; i < self->placements->len; i++)
    {
      const ImagePlacement *p = &g_array_index (self->placements, ImagePlacement, i);
      GdkTexture *texture;
      graphene_rect_t dest;
      int image_width, image_height;

      if (p->layer != layer || (texture = image_texture (self, p->image_id, p->generation)) == NULL)
        continue;
      if (!clipped)
        {
          gtk_snapshot_push_clip (snapshot, &GRAPHENE_RECT_INIT (0, 0, (float) (self->columns * cw),
                                                                (float) (self->n_rows * ch)));
          clipped = TRUE;
        }
      image_width = gdk_texture_get_width (texture);
      image_height = gdk_texture_get_height (texture);
      dest = GRAPHENE_RECT_INIT ((float) (p->column * cw + (int) p->offset_x),
                                 (float) (p->row * ch + (int) p->offset_y),
                                 (float) p->width, (float) p->height);
      if (p->source_x == 0 && p->source_y == 0 && p->source_width == (guint32) image_width
          && p->source_height == (guint32) image_height)
        gtk_snapshot_append_scaled_texture (snapshot, texture, GSK_SCALING_FILTER_LINEAR, &dest);
      else if (p->source_width > 0 && p->source_height > 0)
        {
          /* Part of the image: the whole of it, scaled so the part fills
           * the placement, cut to the placement. */
          float sx = dest.size.width / (float) p->source_width;
          float sy = dest.size.height / (float) p->source_height;
          gtk_snapshot_push_clip (snapshot, &dest);
          gtk_snapshot_append_scaled_texture (snapshot, texture, GSK_SCALING_FILTER_LINEAR,
                                              &GRAPHENE_RECT_INIT (dest.origin.x - (float) p->source_x * sx,
                                                                   dest.origin.y - (float) p->source_y * sy,
                                                                   (float) image_width * sx,
                                                                   (float) image_height * sy));
          gtk_snapshot_pop (snapshot);
        }
    }
  if (clipped)
    gtk_snapshot_pop (snapshot);
}

static gboolean
on_animation_frame (gpointer data)
{
  GtkGhosttyTerminal *self = data;
  self->animation_id = 0;
  gtk_widget_queue_draw (GTK_WIDGET (self));
  return G_SOURCE_REMOVE;
}

/* Animated images advance with time: once per frame, and a redraw when the
 * next one is due. */
static void
tick_animations (GtkGhosttyTerminal *self)
{
  GhosttyKittyGraphics graphics = kitty_graphics (self);
  guint64 now = (guint64) (g_get_monotonic_time () / 1000), next = 0;

  if (graphics == NULL || self->placements->len == 0
      || ghostty_kitty_graphics_animation_tick (graphics, now, &next) != GHOSTTY_SUCCESS)
    return;
  if (self->animation_id == 0)
    self->animation_id = g_timeout_add ((guint) CLAMP (next > now ? next - now : 1, 1, 1000),
                                        on_animation_frame, self);
}

void
gtk_ghostty_render_snapshot (GtkWidget *widget, GtkSnapshot *snapshot)
{
  GtkGhosttyTerminal *self = GTK_GHOSTTY_TERMINAL (widget);
  GhosttyRenderStateColors colors = GHOSTTY_INIT_SIZED (GhosttyRenderStateColors);
  GhosttyRenderStateDirty dirty = GHOSTTY_RENDER_STATE_DIRTY_FULL;
  GdkRGBA fg, bg;
  int cw, ch;
  guint y = 0;
  gint64 hover_y = G_MININT64 / 2;   /* the hovered link's first viewport row, above the view perhaps */

  gtk_ghostty_render_ensure_metrics (self);
  cw = self->cell_width;
  ch = self->cell_height;

  ghostty_render_state_update (self->render_state, self->terminal);
  ghostty_render_state_get (self->render_state, GHOSTTY_RENDER_STATE_DATA_COLORS, &colors);
  ghostty_render_state_get (self->render_state, GHOSTTY_RENDER_STATE_DATA_DIRTY, &dirty);
  fg = rgba (colors.foreground);
  bg = rgba (colors.background);

  /* The rows hold resolved colours, and a program that changes the default
   * ones (OSC 10 and 11) does not make them dirty. */
  if (!gdk_rgba_equal (&fg, &self->row_fg) || !gdk_rgba_equal (&bg, &self->row_bg))
    {
      g_ptr_array_set_size (self->row_cache, 0);
      self->row_fg = fg;
      self->row_bg = bg;
    }

  /* Rebuild only dirty rows; Pango shaping is the expensive part, and on
   * Windows font fallback makes it far more so. */
  ghostty_render_state_get (self->render_state, GHOSTTY_RENDER_STATE_DATA_ROW_ITERATOR, &self->rows);
  while (ghostty_render_state_row_iterator_next (self->rows))
    {
      bool row_dirty = true;
      ghostty_render_state_row_get (self->rows, GHOSTTY_RENDER_STATE_ROW_DATA_DIRTY, &row_dirty);
      if (y >= self->row_cache->len)
        g_ptr_array_add (self->row_cache, build_row (self, &fg, &bg));
      else if (dirty == GHOSTTY_RENDER_STATE_DIRTY_FULL || row_dirty)
        {
          row_free (g_ptr_array_index (self->row_cache, y));
          g_ptr_array_index (self->row_cache, y) = build_row (self, &fg, &bg);
        }
      y++;
    }
  if (y < self->row_cache->len)
    g_ptr_array_set_size (self->row_cache, y);
  gather_images (self);
  ghostty_render_state_clean (self->render_state);

  append_rect (snapshot, &bg, 0, 0, (float) gtk_widget_get_width (widget), (float) gtk_widget_get_height (widget));
  /* The grid inside the padding (which the background above fills). */
  gtk_snapshot_save (snapshot);
  gtk_snapshot_translate (snapshot, &GRAPHENE_POINT_INIT ((float) self->padding_x, (float) self->padding_y));
  draw_images (self, snapshot, GHOSTTY_IMAGE_LAYER_BELOW_BACKGROUND, cw, ch);

  if (self->hover_row >= 0)
    {
      GhosttyTerminalScrollbar bar = { 0 };
      if (ghostty_terminal_get (self->terminal, GHOSTTY_TERMINAL_DATA_SCROLLBAR, &bar) == GHOSTTY_SUCCESS)
        hover_y = self->hover_row - (gint64) bar.offset;
    }

  for (y = 0; y < self->row_cache->len; y++)
    {
      Row *row = g_ptr_array_index (self->row_cache, y);
      float top = (float) y * ch;
      for (guint i = 0; i < row->bgs->len; i++)
        {
          Span *span = &g_array_index (row->bgs, Span, i);
          append_rect (snapshot, &span->color, (float) (span->x * cw), top, (float) (span->n * cw), (float) ch);
        }
    }
  draw_images (self, snapshot, GHOSTTY_IMAGE_LAYER_BELOW_TEXT, cw, ch);
  for (y = 0; y < self->row_cache->len; y++)
    {
      Row *row = g_ptr_array_index (self->row_cache, y);
      float top = (float) y * ch;
      for (guint i = 0; i < row->boxes->len; i++)
        {
          BoxCell *box = &g_array_index (row->boxes, BoxCell, i);
          draw_symbol (snapshot, box->c, &box->fg, box->x * cw, (int) y * ch, cw, ch);
        }
      for (guint i = 0; i < row->runs->len; i++)
        {
          Run *run = &g_array_index (row->runs, Run, i);
          float left = (float) (run->x * cw), width = (float) (run->n * cw);
          draw_layout (snapshot, run->layout, &run->fg, left, top, run->scale);
          float under = top + (float) (self->ascent + 2);
          if (run->underline)
            append_rect (snapshot, &run->fg, left, under, width, 1);
          else
            {
              /* The hovered link solid, as VTE draws it; OSC 8 links dashed. */
              int from = run->x, to = run->x;  /* the hovered part, if any */
              if (hover_y >= 0 - (gint64) self->hover_rows && (gint64) y >= hover_y
                  && (gint64) y < hover_y + self->hover_rows && self->hover_row >= 0)
                {
                  int first = (gint64) y == hover_y ? (int) self->hover_start : 0;
                  int last = (gint64) y == hover_y + self->hover_rows - 1 ? (int) self->hover_end : (int) self->columns;
                  from = CLAMP (first, run->x, run->x + run->n);
                  to = CLAMP (last, from, run->x + run->n);
                  append_rect (snapshot, &run->fg, (float) (from * cw), under, (float) ((to - from) * cw), 1);
                }
              if (run->hyperlink)
                {
                  append_dashes (snapshot, &run->fg, left, under, (float) ((from - run->x) * cw));
                  append_dashes (snapshot, &run->fg, (float) (to * cw), under,
                                 (float) ((run->x + run->n - to) * cw));
                }
            }
          if (run->strike)
            append_rect (snapshot, &run->fg, left, top + (float) (ch / 2), width, 1);
          if (run->overline)
            append_rect (snapshot, &run->fg, left, top + 1, width, 1);
        }
    }
  draw_images (self, snapshot, GHOSTTY_IMAGE_LAYER_ABOVE_TEXT, cw, ch);
  if (!draw_preedit (self, snapshot, &fg, &bg))
    draw_cursor (self, snapshot, &colors, &fg, &bg);
  gtk_snapshot_restore (snapshot);
  tick_animations (self);
}

/* ---------------------------------------------------------------- setup */

void
gtk_ghostty_render_init (GtkGhosttyTerminal *self)
{
  self->row_cache = g_ptr_array_new_with_free_func (row_free);
  self->placements = g_array_new (FALSE, TRUE, sizeof (ImagePlacement));
  self->textures = g_hash_table_new_full (NULL, NULL, NULL, cached_image_free);
}
