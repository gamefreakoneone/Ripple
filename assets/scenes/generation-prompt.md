# Indian household reference

The supplied 1672 × 941 PNG is authoritative. No regeneration was performed. This describes the scene for continuity checks.

Sunny middle-class Indian home from a fixed elevated CCTV viewpoint. Empty room with no person or mobility aid. Closed wooden entrance at left, no visible entrance switch, raised medicine shelf, wooden stool, footwear, newspaper stacks and a shopping bag. Sofa, coffee table, curled rug edge and plastic chair leave narrow passages. A small grilled window with floral curtains sits beside an elevated landline and book. Preserve the unlit pull-chain lamp, CRT television, extension board and drinking glasses on the side table.

Rebuild the derivative from the repository root with a proportional Lanczos scale and center crop.

```powershell
conda run -n Ripple ffmpeg -loglevel error -y -i assets/scenes/living-room-original.png -vf "scale=1248:704:force_original_aspect_ratio=increase:flags=lanczos,crop=1248:704,setsar=1" -frames:v 1 assets/scenes/living-room-pan2.png
```

Introduce the grandfather by text only at the first step in each branch. See [agent design](../../docs/agent-design.md).
