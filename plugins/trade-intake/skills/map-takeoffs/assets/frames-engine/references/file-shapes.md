# File shapes

Every position is in **page pixels** of `JOB/read/pages/pNN.png` (150 dpi). Every number copied from
the drawing is copied exactly as printed, with the words it came from in `quote`.

## read/sheets.json (mode `sheets`)
```json
{"sheets": [{"page": 2, "kind": "plan", "title": "Ground Floor Plan", "scale": "1:100 at A3"},
            {"page": 12, "kind": "schedule", "title": "Window and Door Schedule", "scale": "1:50 at A3"}]}
```
`kind`: site, plan, roof, elevation, section, setout, schedule, details, other.

## read/schedule.json (mode `key`)
```json
{"tag_style": {"looks_like": "small capital text tag beside the opening, in the wall line",
               "example_page": 2, "example_box": [1360, 646, 1394, 662],
               "window_prefixes": ["W"], "door_prefixes": ["D", "SD", "HD"]},
 "rows": [{"tag": "W6", "type_text": "CW CW over FG", "w_mm": 1500, "h_mm": 1650, "sill_mm": 600,
           "qty": null, "quote": "W6 W7 W8 W9 W10 W11 W13 W14: 1500 x 1650, sill 600", "notes": ""}],
 "notes": ["Overall window dimensions nominal only - check measure existing opening on site prior to ordering"]}
```
`qty` only when the schedule prints one; otherwise `null` and code counts the tags on the plans.
`type_text` uses the drawing's own codes; `data/rules.yaml` `code_patterns` maps them to the range.

## read/tile-reads/<tile id>.json (mode `tiles`)
```json
{"tile": "p03-01", "tags": [{"tag": "W9", "box": [1359, 600, 1393, 616], "confidence": "high"}],
 "unsure": [{"box": [1500, 700, 1560, 760], "question": "An opening with no tag: is it a window?", "guess": "Yes"}]}
```

## read/design-read.json (mode `fixed`)
```json
{"head_line": {"mm": 2250, "quote": "window heads in line at 2250", "page": 9},
 "door_height": {"mm": 2290, "quote": "door frames 2290", "page": 9},
 "levels": [{"name": "Upper", "floor_above_ground_mm": 3000, "quote": "read off Section AA, not printed"}],
 "rooms": [{"name": "Bedroom 2", "level": "Upper", "use": "bedroom", "page": 3, "box": [1331, 600, 1511, 855]}],
 "openings": [{"id": "W9", "elevation": "North", "level": "Upper", "room": "Bedroom 2",
               "use": "bedroom_upper", "page": 6, "box": [1198, 575, 1283, 670], "door": false}],
 "unsure": []}
```
A person's revision may add to an opening: `"type"`, `"drawn_w_mm"`, `"sill_mm"`, with their words in `"quote"`.

## read/massing.json (mode `massing`, for step 6)
```json
{"plan_page": 2, "plan_levels": {"2": "Ground", "3": "Upper"}, "levels": {"Ground": 175, "Upper": 3175},
 "volumes": [{"name": "Upper storey", "box": [771, 608, 1892, 955], "z0_mm": 3760, "z1_mm": 5575, "wall": "weatherboard",
              "roof": {"type": "gable", "pitch_deg": 32, "ridge": "long", "eave_overhang_mm": 800, "gable_overhang_mm": 600}},
             {"name": "Entry portico", "box": [771, 630, 820, 705], "z0_mm": 0, "z1_mm": 2700, "void": true}],
 "elevations": {"North": {"page": 6, "left_px": 717, "ground_px": 891}},
 "other_openings": [{"name": "Garage door", "elevation": "West", "box": [1225, 718, 1436, 876]}],
 "unsure": []}
```
Boxes are ground-plan page pixels; heights in mm above the lowest ground. Worked example:
`examples/telopea/read/massing.json`.

## JOB/job.yaml (the checklist)
Written by `job-sheet`. Wind class, BAL, energy values, material, colour, glass, flyscreens, notes.

## JOB/answers.json
Written by `answer` only. Never edited by hand.
