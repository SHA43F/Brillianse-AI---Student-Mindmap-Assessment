# Brillianse AI dark theme

The application uses the dark direction of [brillianse.ai](https://brillianse.ai/)
and the card hierarchy of the supplied `brillianse-deck-v2.pdf`.

## Palette and visual hierarchy

| Token | Value | Use |
| --- | --- | --- |
| Background | `#050713` | Application canvas, from the website palette |
| Surface | `#0a0c18` | Workspace frame |
| Surface 2 | `#121529` | Controls and secondary surfaces |
| Cyan accent | `#00d9ff` | Main actions, active navigation, improvement chart |
| Brand blue | `#2166ff` | Priority accents, derived from the deck's blue direction |
| Teal | `#00f0c8` | Positive status vocabulary |
| Main text | `#edf0f7` | Readable text on dark surfaces |
| Muted text | `#a2a6bb` | Supporting copy |
| Warning | `#ffc56b` | Established-pattern warnings and processing notices |
| Error | `#ff96b2` | Errors and destructive actions |

The deck's grouped result/readiness cards inform the overview layout. The website's
navy-black surfaces, cyan emphasis and lower-case wordmark inform the dark version.
No readiness scores or other deck-only product features were added to the prototype.

Lato is the first preferred typeface, followed by Segoe UI and Arial. The theme does
not download fonts or any other remote assets. The installed fallback is used when
Lato is unavailable. Small section labels use the system monospace stack.

## Implementation

- `mindmap/static/theme.css` contains readable color tokens and the complete dark
  component styling. It loads after the existing layout stylesheet, preserving
  established structural and responsive behavior.
- `mindmap/templates/dashboard.html` loads the theme, sets the browser theme color,
  updates the Brillianse wordmark, and adds decorative, accessible navigation SVGs.
- Forms, native controls, tables, feedback, evidence, strategy, empty states,
  loading/error messages, charts and the invite screen all use dark surfaces.
- Status labels remain visible in text. Color is not the only distinction between
  neutral, positive, warning and error states. Keyboard focus remains visible, and
  reduced-motion preferences are supported.

Application logic, scoring, samples, memory rules, APIs, role checks and credentials
are unchanged. No database migration or additional dependency is required.

## Verification

- All 41 regression tests passed on a disposable copy.
- Browser checks covered every primary view, A1/A2 loading, early improvement,
  strategy generation, prompt comparison, reviewer sign-in and return to the
  student workspace.
- Desktop rendering was visually reviewed. Mobile width 390 and tablet width 768
  were checked for horizontal overflow; neither overflowed.
- Browser console checks returned no warnings or errors during those checks.

Restart the running app if it caches template responses, then refresh the browser.
For a hosted version, commit the three changed/new files, push and redeploy through
the existing process. Storage, access settings and secrets do not need changes.
