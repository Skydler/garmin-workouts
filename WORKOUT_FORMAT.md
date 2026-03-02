# Workout YAML Format Specification

This document defines the YAML format used to describe running workouts for upload to Garmin Connect.

## File Structure

Each YAML file contains a list of one or more workouts. Place files in the `workouts/` directory with a `.yaml` extension.

```yaml
- name: "Workout Name"
  description: "Optional description text"
  date: 2026-03-15  # Optional: schedule on this date (YYYY-MM-DD)
  steps:
    - <step definition>
    - <step definition>
    - ...
```

### Workout Fields

| Field | Required | Type | Description |
|-------|----------|------|-------------|
| `name` | Yes | string | Workout name displayed in Garmin Connect |
| `description` | No | string | Optional description text |
| `date` | No | date (`YYYY-MM-DD`) | If set, schedules the workout on this date in the Garmin calendar |
| `steps` | Yes | list | Ordered list of step definitions |

## Step Types

There are 6 step types. Each step is a YAML mapping with exactly one key identifying the type.

### 1. Warmup

A warmup step at the beginning of a workout. Duration only, no pace target.

```yaml
- warmup: 15min
```

### 2. Cooldown

A cooldown step at the end of a workout. Duration only, no pace target.

```yaml
- cooldown: 10min
```

### 3. Interval

A work interval. Supports time or distance end conditions, optional pace target, and optional label.

```yaml
# Time-based, no pace target (free effort)
- interval: 15min
  label: "Cuestas"

# Time-based with pace target
- interval: 30min @ 6:00

# Distance-based with pace target
- interval: 4km @ 5:25

# Distance-based with explicit pace range
- interval: 400m @ 3:40-4:30
  label: "Progressive 400s"

# Time-based, short interval (used for strides)
- interval: 15s
```

### 4. Recovery

A recovery jog between intervals. Duration only, no pace target.

```yaml
- recovery: 45s
- recovery: 1min
```

### 5. Rest

A standing rest (no movement) between intervals. Duration only, no pace target.

```yaml
- rest: 30s
- rest: 1min30s
```

### 6. Repeat

A repeat group that loops its nested steps a given number of iterations.

```yaml
# Basic repeat
- repeat: 4x
  steps:
    - interval: 15s
    - recovery: 45s

# Repeat with skip_last_rest (omits the last rest/recovery in the final iteration)
- repeat: 6x skip_last_rest
  steps:
    - interval: 400m @ 4:00
    - rest: 30s

# Nested repeats (2 levels deep)
- repeat: 6x skip_last_rest
  steps:
    - repeat: 2x skip_last_rest
      steps:
        - interval: 400m @ 3:40-4:30
        - rest: 30s
    - rest: 1min30s
```

The `skip_last_rest` flag tells Garmin to omit the last rest or recovery step in the final iteration of the repeat group.

## Value Formats

### Duration

Durations represent time and are used for warmup, cooldown, interval (time-based), recovery, and rest steps.

| Format | Example | Meaning |
|--------|---------|---------|
| `<N>s` | `15s`, `30s`, `90s` | N seconds |
| `<N>min` | `15min`, `40min` | N minutes |
| `<N>min<M>s` | `1min30s`, `2min15s` | N minutes and M seconds |
| `<N>h` | `1h` | N hours |
| `<N>h<M>min` | `1h30min` | N hours and M minutes |

All durations are converted to seconds internally.

### Distance

Distances are used for interval steps with distance-based end conditions.

| Format | Example | Meaning |
|--------|---------|---------|
| `<N>m` | `400m`, `200m`, `800m` | N meters |
| `<N>km` | `1km`, `4km` | N kilometers |
| `<N.D>km` | `4.5km`, `0.5km` | Decimal kilometers |

All distances are converted to meters internally.

### Pace

Pace targets define a min/km pace range for interval steps. Pace is specified after the `@` symbol in an interval definition.

| Format | Example | Meaning |
|--------|---------|---------|
| `@ M:SS` | `@ 5:25` | Target pace with automatic +/-10s range. `@ 5:25` becomes range 5:15 to 5:35 per km |
| `@ M:SS-M:SS` | `@ 3:40-4:30` | Explicit pace range. First value is the fast (lower) end, second is the slow (upper) end |

When using the single-pace shorthand (`@ 5:25`), the system automatically creates a range of +/-10 seconds around the target pace. This means:
- `@ 5:25` becomes fast=5:15/km, slow=5:35/km
- `@ 6:00` becomes fast=5:50/km, slow=6:10/km

When using the explicit range (`@ 3:40-4:30`), the values are used directly:
- First value (`3:40`) = fast pace (lower bound, faster)
- Second value (`4:30`) = slow pace (upper bound, slower)

## Complete Examples

### Example 1: Simple Tempo Run

```yaml
- name: "Tempo 30min"
  description: "Easy warmup, 30min tempo, cooldown"
  steps:
    - warmup: 15min
    - interval: 30min @ 5:30
    - cooldown: 10min
```

### Example 2: Interval Workout with Strides

```yaml
- name: "3x1Km Progresivo"
  date: 2026-03-09
  description: "15' e/c + 4x15\", 3x1Km (5'10\"/5'/4'50\") c/1', 10' reg"
  steps:
    - warmup: 15min
    - repeat: 4x
      steps:
        - interval: 15s
        - recovery: 45s
    - interval: 1km @ 5:10
      label: "1Km a 5'10\"/km"
    - recovery: 1min
    - interval: 1km @ 5:00
      label: "1Km a 5'00\"/km"
    - recovery: 1min
    - interval: 1km @ 4:50
      label: "1Km a 4'50\"/km"
    - cooldown: 10min
```

### Example 3: Complex Nested Repeats

```yaml
- name: "6x(2x400m) Progressive"
  date: 2026-03-05
  description: "15' e/c + 4x15\", 6x(2x400m c/30\") c/1'30\" e/bloques"
  steps:
    - warmup: 15min
    - repeat: 4x
      steps:
        - interval: 15s
        - recovery: 45s
    - repeat: 6x skip_last_rest
      steps:
        - repeat: 2x skip_last_rest
          steps:
            - interval: 400m @ 3:40-4:30
              label: "4:20 y -4\" x bloque"
            - rest: 30s
        - rest: 1min30s
    - cooldown: 10min
```

### Example 4: Progressive Tempo

```yaml
- name: "Tempo Progresivo"
  steps:
    - interval: 30min @ 6:00
      label: "30' a 6'/km"
    - interval: 20min @ 5:50
      label: "20' a 5'50\"/km"
    - interval: 10min @ 5:40
      label: "10' a 5'40\"/km"
    - cooldown: 10min
```

### Example 5: Easy Recovery Run with Strides

```yaml
- name: "Regenerativo + Strides"
  steps:
    - warmup: 40min
    - repeat: 4x
      steps:
        - interval: 15s
        - recovery: 45s
```

### Example 6: Multiple Workouts in One File

```yaml
- name: "Week 4 - Day 1"
  date: 2026-03-02
  steps:
    - warmup: 15min
    - interval: 4km @ 5:25
    - cooldown: 15min

- name: "Week 4 - Day 2"
  date: 2026-03-05
  steps:
    - warmup: 15min
    - interval: 30min @ 5:30
    - cooldown: 10min
```

## Parsing Rules

1. **Step type detection**: Each step mapping must have exactly one of these keys: `warmup`, `cooldown`, `interval`, `recovery`, `rest`, `repeat`. The value of that key is the step's parameters.
2. **Interval parsing**: The interval value string is split on ` @ ` to separate the duration/distance portion from the optional pace portion.
3. **Duration vs distance**: If the value ends in `s`, `min`, or `h` (with possible combinations), it is a duration. If it ends in `m` or `km`, it is a distance. The `m` suffix is only treated as meters when the preceding characters are digits (to avoid ambiguity with `min`).
4. **Repeat parsing**: The repeat value string is parsed for the iteration count (digits before `x`) and the optional `skip_last_rest` flag.
5. **Label field**: The optional `label` field on an interval step sets the `description` field in the Garmin step payload.
6. **Nesting**: Repeat groups can contain any step types including other repeat groups. Maximum observed nesting depth is 2 levels.
