# B4Artists Toolkit

Two animation add-ons for **Bforartists** (the Blender fork), plus an optional rigging add-on, BoneCraft. All of them are **Bforartists-exclusive** — they do not run on standard Blender.

| Tool | Version | What it does |
|---|---|---|
| **Anim Assist** | 12.11.2 | Animation tools for key editing, breakdowns, retiming, matching, mirroring, baking, layers and lipsync. Seven Timeline families expose 96 searchable actions. Ten configurable numeric tools offer inline or popout sliders in a row at the bottom of the Timeline, with per-tool settings and user-named layouts. A stage dropdown (All, Block, Spline, Polish, Deliver) gives each animation phase its own customisable toolset; Find searches every tool and Hover Explainers can be Full, Short or Off. Includes editor-specific NLA, Graph and Dope Sheet sidebars, plus adaptive Drivers controls for response curves, native settings and diagnostics. Inspired by Maya's AnimBot. |
| **Ghost Tool** | 4.3.3 | Direct viewport tools with hold-open settings, separate Before/Ahead sample counts, persistent marker dragging and explicit Wire/Solid styles. Ghost keyframe visualization and manipulation: generates draggable in-between markers in 3D space and recalculates f-curves live. Includes onion skinning, motion trails, easing presets, snapshots, Physics Feel archetypes, and Visual Diff Mode. Persistent Top Toolbar, right sidebar and left Tool Shelf locations share feature controls. Marker and Compare target names fold independently. Cached visibility controls preserve previews. Ghosts pause during native gestures and refresh after animation edits settle. Live marker and skin updates default off. |
| **BoneCraft** | 9.4.0 | Auto-rigging for humanoid characters (VRoid/VRM and similar): a Rig Builder wizard that finds the joints on the mesh, generates a skeleton and skin weights, then builds an animator control rig: IK/FK arms and legs with no-pop switching, a Control Picker, twist bones, joint corrective shapes, skirt/dress bones, and face controls (eye aim, blinks, jaw with lip follow). Includes rig preparation for mapping, pose preview and baking deform-only copies. Also retargets walk/run clips and exports to VRChat, Unity and Unreal, with an optional T-pose export. Manual: [bonecraft/docs](bonecraft/docs/README.md). |

BoneCraft is the **advanced version of [BoneForge](https://github.com/Axleonex/BoneForge_ALTERNATIVE_CATS_for_5.0_Blender)**, the free rigging and avatar add-on for standard Blender. It includes everything in BoneForge plus advanced rigging tools that are not available in the open Blender version (see the comparison in [`docs/bonecraft/`](docs/bonecraft/)). It is a separate, optional add-on for rigging characters before you animate them with the tools above. You don't need it to use Anim Assist or Ghost Tool, and they don't need it.

See [`docs/bonecraft/`](docs/bonecraft/) for a short guide.

If you hit an issue, please open an [issue](https://github.com/Axleonex/B4Artists_Toolkit/issues) with a screenshot and the steps that caused it.

## Download

Install add-on ZIPs directly in your existing Bforartists installation.

| Add-on | Direct download |
|---|---|
| Anim Assist 12.11.2 | [b4_anim_assist_v12.11.2.zip](https://github.com/Axleonex/B4Artists_Toolkit/releases/download/anim-assist-v12.11.2/b4_anim_assist_v12.11.2.zip) |
| Ghost Tool 4.3.3 | [b4_ghost_tool_v4.3.3.zip](https://github.com/Axleonex/B4Artists_Toolkit/releases/download/ghost-v4.3.3/b4_ghost_tool_v4.3.3.zip) |
| BoneCraft 9.4.0 | [BoneCraft-BFA-9.4.0.zip](https://github.com/Axleonex/B4Artists_Toolkit/releases/download/bonecraft-v9.4.0/BoneCraft-BFA-9.4.0.zip) |

See the release notes and install archive. [BoneCraft 9.4.0](https://github.com/Axleonex/B4Artists_Toolkit/releases/tag/bonecraft-v9.4.0)

## Browse the source

The unpacked, readable source for each tool is in this repository so you can read it on GitHub without downloading anything:

- [`anim_assist/`](anim_assist/) — Anim Assist source (`core/`, `operators/`, `ui/`, `tests/`)
- [`ghost_tool/`](ghost_tool/) — Ghost Tool source
- [`bonecraft/boneforge/`](bonecraft/boneforge/) — BoneCraft 9.4.0 source

BoneCraft 9.4.0 adds reviewed bone mapping, rest-pose previews, and deform-only copies for rigs including Rigify and Auto-Rig Pro. [Rig preparation guide](bonecraft/docs/rig-preparation.md) | [Release notes](docs/bonecraft/releases/9.4.0/RELEASE-NOTES.md).

BoneCraft 9.2.19 fixes the Auto-Rig wizard's placement axis locks — finger markers and unplaced midline markers now honour them and locked axes hold through the surface snap — and sharpens marker auto-detection with arm-trace collapse recovery and a ground-plane clamp for toe/heel, cutting median marker error from 8.4% to 4.4% of body height. [Release notes](docs/bonecraft/releases/9.2.19/RELEASE-NOTES.md).

BoneCraft 9.2.18 removes a reserved-property startup diagnostic in mechanism forms while keeping older saved forms readable. [Release notes](docs/bonecraft/releases/9.2.18/RELEASE-NOTES.md).

BoneCraft 9.2.17 adds Unity/Unreal export naming presets and repairs
export/cleanup from Pose and Edit Mode. [Release notes](docs/bonecraft/releases/9.2.17/RELEASE-NOTES.md) and
[export naming guide](bonecraft/docs/export-bone-naming.md).

## Documentation

Human-readable manuals are in [`docs/`](docs/):

- [Anim Assist 12.11.2 translated manuals](https://github.com/Axleonex/B4Artists_Toolkit/blob/anim-assist-v12.11.2/docs/anim_assist/translations/README.md) cover all six interface languages.

- [Anim Assist 12.11.1](anim_assist/CHANGELOG.md#12111-timeline-undo-history) removes duplicate Undo entries from Find and native menu actions while preserving direct toolbar and slider history.
- [Anim Assist 12.11.0](anim_assist/CHANGELOG.md#12110-adaptive-drivers-editor) adapts the sidebar and header menu to Drivers mode, adds driver response editing and selected-driver diagnostics, and opens native driver settings. Existing animation-editor layouts remain available in their own modes.
- [Anim Assist 12.10.3](anim_assist/CHANGELOG.md#12103-timeline-hover-help-and-performance) keeps hover help clear of the toolbar, prevents duplicate tooltips, and reduces repeated work during redraws and slider previews.
- [Anim Assist 12.10.2](anim_assist/CHANGELOG.md#12102-fixed-timeline-toolbar-height-and-clicks) keeps Timeline toolbar buttons at full height, prevents clicks from reaching the Timeline underneath, and closes Settings on outside clicks.
- [Anim Assist 12.10.1](anim_assist/CHANGELOG.md#12101--timeline-toolbar-click-targets) ? scrollbar clearance and taller Timeline toolbar buttons and click areas.
- [Anim Assist 12.10.0](docs/anim_assist/releases/12.10.0/RELEASE-NOTES.md) — stage toolsets: each stage has its own customisable tools, saved with named layouts. [Qualification](docs/anim_assist/releases/12.10.0/qualification.md).
- [Anim Assist 12.9.1](docs/anim_assist/releases/12.9.1/RELEASE-NOTES.md) — stage tab fixes: the All tab, stable tabs while switching stage, per-workspace stage. [Qualification](docs/anim_assist/releases/12.9.1/qualification.md).
- [Anim Assist 12.9.0](docs/anim_assist/releases/12.9.0/RELEASE-NOTES.md) — Timeline stage tabs filter the bottom row by animation stage without changing saved layouts. [Qualification](docs/anim_assist/releases/12.9.0/qualification.md).
- [Anim Assist 12.8.0](docs/anim_assist/releases/12.8.0/RELEASE-NOTES.md) — NLA clip arrangement and corrections, Graph/Dope Sheet refinements, preserved baking and selected-key scope fixes. [Qualification and screenshots](docs/anim_assist/releases/12.8.0/qualification.md) records the checks and limits. [Suite manuals](docs/anim_assist/) cover the other animation tools.
- [Ghost Tool 4.3.3](docs/ghost_tool/releases/4.3.3/RELEASE-NOTES.md) lets markers and onion-skin previews work alongside Anim Assist's idle Timeline toolbar while preserving protection during active editing gestures.
- [`docs/ghost_tool/`](docs/ghost_tool/) — Ghost Tool 4.3.1 guide, PDF, toolbar reference and installation archive
- [Ghost Tool manual translations](docs/ghost_tool/translations/README.md) — Chinese, French, Japanese, Korean, Portuguese and Spanish editions for 4.3.1, with PDFs.
- [`bonecraft/docs/`](bonecraft/docs/) — BoneCraft documentation and manual translation status

## Requirements

- Anim Assist, Ghost Tool and BoneCraft require Bforartists.

## License

Released under the **GNU General Public License v2.0 or later** — see [`LICENSE`](LICENSE).

BoneCraft 9.2.17 repairs MMD/PMX installation and the material atlas combiner.
Both source lists include Select All / Deselect All. Details fold away from the
Analyze, choose sources, Bake Checked Sources workflow.
[Fixes and verification](bonecraft/docs/material-combiner-fixes-2026-10-23.md).
