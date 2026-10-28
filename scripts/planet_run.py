"""Thermobox Planet-scale scenario runner (Card PC).

Simulates an Earth-sized world map with many emergent social groups, continents,
and bands of founders placed across land weighted by capacity.
"""
from __future__ import annotations

import argparse
import colorsys
from collections import Counter
import os
from pathlib import Path
import sys
import time
from typing import Any, Sequence
import warnings

import numpy as np

# Set dummy video driver for headless environments before importing pygame
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

# Ensure workspace root is on sys.path
_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from thermobox.contracts import WorldConfig
from thermobox.sim import Sim


def label_continents(land_mask: np.ndarray, wrap_x: bool = True) -> tuple[np.ndarray, dict[int, int]]:
    """Labels connected components of land_mask (True=land) using flood-fill.

    Parameters:
        land_mask: 2D boolean array where True indicates land.
        wrap_x: Whether longitude wraps across the date line (left-right edges).

    Returns:
        (labels, sizes):
            labels: 2D int32 array (0=water, 1..C=continent ID sorted by descending size).
            sizes: dict mapping continent ID -> cell count.
    """
    h, w = land_mask.shape
    visited = np.zeros((h, w), dtype=bool)
    raw_labels = np.zeros((h, w), dtype=np.int32)
    component_sizes: dict[int, int] = {}
    curr_label = 0

    for r in range(h):
        for c in range(w):
            if land_mask[r, c] and not visited[r, c]:
                curr_label += 1
                q = [(r, c)]
                visited[r, c] = True
                raw_labels[r, c] = curr_label
                size = 0
                head = 0
                while head < len(q):
                    cr, cc = q[head]
                    head += 1
                    size += 1

                    neighbors: list[tuple[int, int]] = []
                    if cr > 0:
                        neighbors.append((cr - 1, cc))
                    if cr + 1 < h:
                        neighbors.append((cr + 1, cc))
                    if wrap_x:
                        neighbors.append((cr, (cc - 1) % w))
                        neighbors.append((cr, (cc + 1) % w))
                    else:
                        if cc > 0:
                            neighbors.append((cr, cc - 1))
                        if cc + 1 < w:
                            neighbors.append((cr, cc + 1))

                    for nr, nc in neighbors:
                        if land_mask[nr, nc] and not visited[nr, nc]:
                            visited[nr, nc] = True
                            raw_labels[nr, nc] = curr_label
                            q.append((nr, nc))

                component_sizes[curr_label] = size

    # Sort continents descending by size so continent 1 is the largest landmass
    sorted_comps = sorted(component_sizes.items(), key=lambda kv: kv[1], reverse=True)
    remap = np.zeros(curr_label + 1, dtype=np.int32)
    final_sizes: dict[int, int] = {}
    for new_idx, (old_label, sz) in enumerate(sorted_comps, start=1):
        remap[old_label] = new_idx
        final_sizes[new_idx] = sz

    final_labels = remap[raw_labels]
    return final_labels, final_sizes


def get_land_mask(sim: Sim) -> np.ndarray:
    """Extract land mask (True=land, False=water) from sim layers or eco."""
    h, w = sim.cfg.height, sim.cfg.width
    for layer in getattr(sim, "layers", []):
        if hasattr(layer, "terrain") and isinstance(layer.terrain, dict) and "water" in layer.terrain:
            return ~np.asarray(layer.terrain["water"], dtype=bool)
        if hasattr(layer, "land") and isinstance(layer.land, np.ndarray) and layer.land.shape == (h, w):
            return np.asarray(layer.land, dtype=bool)

    # In both GeographyLayer and PlanetLayer, ocean cell caps are strictly 0
    cap_2d = sim.eco.cap.sum(axis=1).reshape(h, w)
    return cap_2d > 0


def place_founders(sim: Sim, band_size: int, rng: np.random.Generator) -> None:
    """Places initial alive agents into small bands across land weighted by capacity."""
    n_alive = int(np.sum(sim.a["alive"]))
    if n_alive == 0:
        return
    alive_indices = np.flatnonzero(sim.a["alive"])
    n_bands = int(np.ceil(n_alive / band_size))
    w = sim.cfg.width
    h = sim.cfg.height

    # 1. Try layer founder_cells helper (card PA)
    band_cells = None
    for layer in getattr(sim, "layers", []):
        if hasattr(layer, "founder_cells"):
            try:
                band_cells = layer.founder_cells(n_bands, rng)
                break
            except Exception as e:
                warnings.warn(f"layer.founder_cells failed: {e}")
                band_cells = None

    if band_cells is not None:
        band_cells_arr = np.asarray(band_cells)
        if band_cells_arr.ndim == 2 and band_cells_arr.shape[1] == 2:
            bx = band_cells_arr[:, 0].astype(np.int16)
            by = band_cells_arr[:, 1].astype(np.int16)
        else:
            flat = band_cells_arr.ravel()
            bx = (flat % w).astype(np.int16)
            by = (flat // w).astype(np.int16)
    else:
        # Fallback: compute capacity across land cells
        cap_2d = None
        for layer in getattr(sim, "layers", []):
            if hasattr(layer, "capacity") and isinstance(layer.capacity, np.ndarray) and layer.capacity.shape == (h, w):
                cap_2d = layer.capacity
                break
        if cap_2d is None:
            cap_2d = sim.eco.cap.sum(axis=1).reshape(h, w)

        land_mask = get_land_mask(sim)
        flat_cap = np.asarray(cap_2d, dtype=np.float64).ravel().copy()
        flat_cap[~land_mask.ravel()] = 0.0
        total_cap = float(np.sum(flat_cap))
        if total_cap > 0:
            probs = flat_cap / total_cap
            chosen = rng.choice(h * w, size=n_bands, replace=True, p=probs)
        else:
            land_idx = np.flatnonzero(land_mask.ravel())
            if len(land_idx) == 0:
                land_idx = np.arange(h * w)
            chosen = rng.choice(land_idx, size=n_bands, replace=True)

        bx = (chosen % w).astype(np.int16)
        by = (chosen // w).astype(np.int16)

    # Place each band's founders at the chosen cell
    for b in range(n_bands):
        start = b * band_size
        end = min((b + 1) * band_size, n_alive)
        idx = alive_indices[start:end]
        sim.a["x"][idx] = bx[b]
        sim.a["y"][idx] = by[b]


def render_maps(sim: Sim, out_prefix: str, land_mask: np.ndarray) -> tuple[str, str]:
    """Renders population density and tribe color PNG maps via pygame dummy."""
    import pygame

    pygame.init()
    try:
        h, w = sim.cfg.height, sim.cfg.width
        alive = sim.a["alive"]
        alive_x = sim.a["x"][alive]
        alive_y = sim.a["y"][alive]

        # 1. Population density map
        density = np.zeros((h, w), dtype=np.int32)
        np.add.at(density, (alive_y, alive_x), 1)

        density_rgb = np.zeros((h, w, 3), dtype=np.uint8)
        # Ocean cells: dark oceanic blue
        density_rgb[~land_mask] = [20, 40, 85]
        # Unoccupied land cells: neutral earthy muted green
        density_rgb[land_mask] = [55, 75, 55]

        occupied = density > 0
        if np.any(occupied):
            max_d = float(np.percentile(density[occupied], 95))
            if max_d <= 0:
                max_d = float(np.max(density[occupied]))
            norm_d = np.clip(density[occupied] / max(1.0, max_d), 0.0, 1.0)
            for idx, ((r, c), val) in enumerate(zip(np.argwhere(occupied), norm_d)):
                # Heatmap: cyan (val=0) -> yellow (val=0.5) -> bright red/orange (val=1.0)
                hue = (1.0 - val) * 0.45  # 0.45 is cyan/green, 0.0 is red
                r_c, g_c, b_c = colorsys.hsv_to_rgb(hue, 0.9, 0.95)
                density_rgb[r, c] = [int(r_c * 255), int(g_c * 255), int(b_c * 255)]

        scale = max(1, min(4, 1080 // max(w, 1)))
        surf_d = pygame.surfarray.make_surface(np.transpose(density_rgb, (1, 0, 2)))
        scaled_d = pygame.transform.scale(surf_d, (w * scale, h * scale))
        density_path = f"{out_prefix}_density.png"
        Path(density_path).parent.mkdir(parents=True, exist_ok=True)
        pygame.image.save(scaled_d, density_path)

        # 2. Tribe labels coloured map
        tribe_rgb = np.zeros((h, w, 3), dtype=np.uint8)
        tribe_rgb[~land_mask] = [20, 40, 85]
        tribe_rgb[land_mask] = [40, 45, 40]

        tribe_layer = next((l for l in getattr(sim, "layers", []) if "Tribe" in type(l).__name__), None)
        tribe_labels = None
        if tribe_layer is not None:
            if hasattr(tribe_layer, "label") and tribe_layer.label is not None:
                tribe_labels = tribe_layer.label
            elif hasattr(tribe_layer, "labels") and tribe_layer.labels is not None:
                tribe_labels = tribe_layer.labels

        if tribe_labels is not None and np.any(alive):
            alive_tribes = tribe_labels[alive]
            # Map each coordinate to a majority tribe label
            cell_tribes: dict[tuple[int, int], int] = {}
            for ax, ay, t_id in zip(alive_x, alive_y, alive_tribes):
                if (ay, ax) not in cell_tribes:
                    cell_tribes[(ay, ax)] = int(t_id)

            for (r, c), t_id in cell_tribes.items():
                if t_id >= 0:
                    hue = float((t_id * 2654435761) % 1000) / 1000.0
                    r_c, g_c, b_c = colorsys.hsv_to_rgb(hue, 0.85, 0.95)
                    tribe_rgb[r, c] = [int(r_c * 255), int(g_c * 255), int(b_c * 255)]
                else:
                    tribe_rgb[r, c] = [180, 180, 180]
        else:
            # Fallback when tribe layer is absent: color by continent or agent presence
            if np.any(occupied):
                tribe_rgb[occupied] = [100, 200, 150]

        surf_t = pygame.surfarray.make_surface(np.transpose(tribe_rgb, (1, 0, 2)))
        scaled_t = pygame.transform.scale(surf_t, (w * scale, h * scale))
        tribe_path = f"{out_prefix}_tribes.png"
        pygame.image.save(scaled_t, tribe_path)

        return density_path, tribe_path
    finally:
        pygame.quit()


def generate_markdown_report(
    sim: Sim,
    tick: int,
    total_ticks: int,
    elapsed: float,
    recent_tps: float,
    overall_tps: float,
    continent_labels: np.ndarray,
    continent_sizes: dict[int, int],
    prev_state: dict[str, Any],
) -> str:
    """Constructs the markdown status report with continents, tribes, violence, and vital rates."""
    cfg = sim.cfg
    alive_mask = sim.a["alive"]
    n_alive = int(np.sum(alive_mask))

    # 1. Population by continent
    land_mask = get_land_mask(sim)
    total_land_cells = int(np.sum(land_mask))
    ax = sim.a["x"][alive_mask]
    ay = sim.a["y"][alive_mask]
    agent_continents = continent_labels[ay, ax]
    pop_by_continent = Counter(agent_continents)

    continent_rows: list[str] = []
    # Major continents in size order
    for c_id, sz in sorted(continent_sizes.items(), key=lambda kv: kv[1], reverse=True)[:10]:
        pop = pop_by_continent.get(c_id, 0)
        pop_share = (pop / n_alive * 100.0) if n_alive > 0 else 0.0
        land_share = (sz / total_land_cells * 100.0) if total_land_cells > 0 else 0.0
        density = (pop / sz) if sz > 0 else 0.0
        continent_rows.append(
            f"| Continent {c_id} | {sz} ({land_share:.1f}%) | {pop} | {pop_share:.1f}% | {density:.3f} |"
        )

    # Off-continent / ocean
    off_continent = pop_by_continent.get(0, 0)
    if off_continent > 0:
        off_share = (off_continent / n_alive * 100.0) if n_alive > 0 else 0.0
        continent_rows.append(f"| Ocean / Off-Continent | 0 (0.0%) | {off_continent} | {off_share:.1f}% | N/A |")

    continents_table = "\n".join(continent_rows)

    # 2. Tribes
    tribe_layer = next((l for l in getattr(sim, "layers", []) if "Tribe" in type(l).__name__), None)
    tribe_lines: list[str] = []
    if tribe_layer is not None:
        t_metrics = tribe_layer.metrics() if hasattr(tribe_layer, "metrics") else {}
        tribe_count = t_metrics.get("tribe_count", "N/A")
        t_median = t_metrics.get("tribe_size_median", "N/A")
        t_p90 = t_metrics.get("tribe_size_p90", "N/A")
        t_max = t_metrics.get("tribe_size_max", "N/A")
        ingroup_bonds = t_metrics.get("ingroup_bond_share", "N/A")
        kin_bonds = t_metrics.get("kin_bond_share", "N/A")
        bond_turnover = t_metrics.get("bond_turnover", "N/A")

        tribe_lines.append(f"- **Tribe Layer**: Active ({type(tribe_layer).__name__})")
        tribe_lines.append(f"- **Tribe Count**: {tribe_count}")
        tribe_lines.append(f"- **Size Distribution**: Median = {t_median}, P90 = {t_p90}, Max = {t_max}")
        tribe_lines.append(f"- **In-Group Bond Share**: {ingroup_bonds}")
        tribe_lines.append(f"- **Kin Bond Share**: {kin_bonds}")
        tribe_lines.append(f"- **Bond Turnover**: {bond_turnover}")
    else:
        tribe_lines.append("- **Tribe Layer**: Absent (skipped with warning)")
        tribe_lines.append("- **Tribe Count**: N/A")
        tribe_lines.append("- **Size Distribution**: N/A (all agents unassociated)")

    tribes_section = "\n".join(tribe_lines)

    # 3. Violence and Trade Rates
    prev_births = prev_state.get("births", 0)
    prev_deaths = prev_state.get("deaths", 0)
    prev_violent = prev_state.get("violent_deaths", 0)
    prev_tick = prev_state.get("tick", 0)
    dt = max(1, tick - prev_tick)

    cur_births = sim.births
    cur_deaths = sim.deaths
    cur_violent = sim.violent_deaths
    cur_trades = sim.trades_total

    inter_seizure_share = "N/A"
    inter_trade_share = "N/A"
    if tribe_layer is not None and hasattr(tribe_layer, "metrics"):
        tm = tribe_layer.metrics()
        if "inter_group_seizure_share" in tm:
            inter_seizure_share = f"{tm['inter_group_seizure_share']:.3f}"
        if "inter_group_trade_share" in tm:
            inter_trade_share = f"{tm['inter_group_trade_share']:.3f}"

    violence_share = (cur_violent / max(1, cur_deaths)) * 100.0

    # 4. Vital Rates
    recent_births = cur_births - prev_births
    recent_deaths = cur_deaths - prev_deaths
    recent_violent = cur_violent - prev_violent
    avg_pop = max(1.0, float(n_alive + prev_state.get("n_alive", n_alive)) / 2.0)
    birth_rate = recent_births / (dt * avg_pop)
    death_rate = recent_deaths / (dt * avg_pop)
    violent_death_rate = recent_violent / (dt * avg_pop)

    # 5. Planetary / Geo metrics
    geo_layer = next(
        (l for l in getattr(sim, "layers", []) if "Planet" in type(l).__name__ or "Geography" in type(l).__name__),
        None,
    )
    geo_name = type(geo_layer).__name__ if geo_layer is not None else "None"
    total_capacity = float(sim.eco.cap.sum())

    report = f"""# Planet Simulation Report: Seed {cfg.seed}

## Execution Status
- **Tick**: {tick} / {total_ticks} (dt: {dt} ticks)
- **Time Elapsed**: {elapsed:.2f} s
- **Performance**: Recent TPS: {recent_tps:.2f} | Overall TPS: {overall_tps:.2f}
- **Population**: {n_alive} alive / {cfg.max_agents} max capacity (Initial: {cfg.n_agents})
- **Geography/Planet Layer**: {geo_name}
- **Land Cells**: {total_land_cells} / {cfg.width * cfg.height} ({total_land_cells / (cfg.width * cfg.height) * 100.0:.1f}% land)
- **Total Planet Capacity**: {total_capacity:.1f}

## Population by Continent
Continents identified via 4-connected flood-fill on planetary land mask (wrapping longitude across the date line):

| Continent | Land Cells (Area %) | Alive Population | Pop Share (%) | Density (agents/cell) |
|---|---|---|---|---|
{continents_table}

## Emergent Tribes & Social Groups
{tribes_section}

## Violence and Trade
- **Total Trades**: {cur_trades}
- **Between-Group Trade Share**: {inter_trade_share}
- **Violent Deaths**: {cur_violent} ({violence_share:.1f}% of all deaths)
- **Between-Group Seizure/Violence Share**: {inter_seizure_share}

## Vital Rates
- **Cumulative Births**: {cur_births} (Recent interval: {recent_births})
- **Cumulative Deaths**: {cur_deaths} (Recent interval: {recent_deaths}, Violent: {recent_violent})
- **Birth Rate**: {birth_rate:.6f} per agent/tick ({recent_births / dt:.2f} births/tick)
- **Death Rate**: {death_rate:.6f} per agent/tick ({recent_deaths / dt:.2f} deaths/tick)
- **Violent Death Rate**: {violent_death_rate:.6f} per agent/tick
- **Net Population Change (interval)**: {recent_births - recent_deaths:+d}
"""
    return report


def run_planet(
    agents: int = 100000,
    ticks: int = 100,
    seed: int = 1,
    width: int = 360,
    height: int = 180,
    band: int = 12,
    flags: str = "",
    out: str | None = None,
    interval: int = 10,
    png: bool = False,
) -> dict[str, Any]:
    """Runs the planet scenario according to Card PC specifications."""
    out_target = out if out is not None else f"reports/planet_{seed}"
    out_path = Path(out_target)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    # 1. Parse extra flags
    flag_dict: dict[str, bool] = {}
    if flags:
        for f in flags.split(","):
            f = f.strip()
            if f and hasattr(WorldConfig, f):
                flag_dict[f] = True

    # 2. Build WorldConfig with geography=True
    cfg = WorldConfig(
        seed=int(seed),
        width=int(width),
        height=int(height),
        n_agents=int(agents),
        max_agents=int(agents * 2),
        geography=True,
        **flag_dict,
    )

    # 3. Wire Geography / Planet Layer
    # Card PA: make_layer(sim) is selected when cfg.geography is True and cfg.width >= 180 and cfg.height >= 90
    # Until it exists, fall back to GeographyLayer and say so
    has_wp_make_layer = False
    wp_module = None
    try:
        import thermobox.world_planet as wp  # type: ignore

        if hasattr(wp, "make_layer"):
            has_wp_make_layer = True
            wp_module = wp
    except (ImportError, AttributeError):
        has_wp_make_layer = False

    planet_layer = None
    if has_wp_make_layer and wp_module is not None:
        # Create sim without GeographyLayer so cap is not scaled twice
        cfg.geography = False
        sim = Sim(cfg)
        cfg.geography = True
        sim.cfg.geography = True
        try:
            planet_layer = wp_module.make_layer(sim)
        except Exception as e:
            warnings.warn(f"make_layer failed: {e}")
            planet_layer = None

        if planet_layer is not None:
            sim.layers.append(planet_layer)
            if not getattr(planet_layer, "_initialized", False) and hasattr(planet_layer, "on_init"):
                planet_layer.on_init()
            print("Using PlanetLayer from thermobox.world_planet")
        else:
            print("thermobox.world_planet.make_layer returned None; falling back to GeographyLayer")
            from thermobox.world_geo import GeographyLayer

            geo_layer = GeographyLayer(sim)
            sim.layers.append(geo_layer)
            geo_layer.on_init()
    else:
        print("thermobox.world_planet not found; falling back to GeographyLayer")
        sim = Sim(cfg)

    # 4. Wire TribeLayer (card PB; skip with a warning if absent)
    tribe_layer = None
    try:
        from thermobox.world_tribes import TribeLayer  # type: ignore

        tribe_layer = TribeLayer(sim)
        sim.layers.append(tribe_layer)
        tribe_layer.on_init()
        print("Using TribeLayer from thermobox.world_tribes")
    except (ImportError, AttributeError) as e:
        warnings.warn(f"TribeLayer absent; skipping: {e}")
        tribe_layer = None

    # 5. Place founders in small bands across land weighted by capacity
    rng = np.random.default_rng(cfg.seed)
    place_founders(sim, band_size=int(band), rng=rng)

    # 6. Precompute land mask and continent labels via flood-fill
    land_mask = get_land_mask(sim)
    continent_labels, continent_sizes = label_continents(land_mask, wrap_x=True)

    # 7. Simulation loop
    k = max(1, int(interval))
    start_time = time.time()
    last_report_time = start_time
    last_report_tick = 0
    prev_state: dict[str, Any] = {
        "tick": 0,
        "births": 0,
        "deaths": 0,
        "violent_deaths": 0,
        "n_alive": int(np.sum(sim.a["alive"])),
    }

    report_text = ""
    for current_tick in range(1, int(ticks) + 1):
        sim.step()

        # Check if periodic report is due or final tick reached
        if current_tick % k == 0 or current_tick == int(ticks):
            now = time.time()
            elapsed = now - start_time
            recent_elapsed = max(1e-6, now - last_report_time)
            recent_ticks = current_tick - last_report_tick
            recent_tps = recent_ticks / recent_elapsed
            overall_tps = current_tick / max(1e-6, elapsed)

            report_text = generate_markdown_report(
                sim=sim,
                tick=current_tick,
                total_ticks=int(ticks),
                elapsed=elapsed,
                recent_tps=recent_tps,
                overall_tps=overall_tps,
                continent_labels=continent_labels,
                continent_sizes=continent_sizes,
                prev_state=prev_state,
            )

            # Write markdown report
            # If target has .md suffix write to it; otherwise write both <out>.md and <out>
            md_path = out_path if out_path.suffix == ".md" else Path(f"{out_target}.md")
            md_path.write_text(report_text, encoding="utf-8")
            if out_path.suffix != ".md":
                out_path.write_text(report_text, encoding="utf-8")

            # Update state for delta tracking
            prev_state = {
                "tick": current_tick,
                "births": sim.births,
                "deaths": sim.deaths,
                "violent_deaths": sim.violent_deaths,
                "n_alive": int(np.sum(sim.a["alive"])),
            }
            last_report_time = now
            last_report_tick = current_tick

    # 8. Optional PNG maps via pygame dummy at the end
    png_paths: tuple[str, str] | None = None
    if png:
        try:
            stem = str(out_path.with_suffix("") if out_path.suffix == ".md" else out_path)
            png_paths = render_maps(sim, stem, land_mask)
            print(f"Rendered PNG maps: {png_paths[0]} and {png_paths[1]}")
        except Exception as e:
            warnings.warn(f"Failed to render optional PNG maps: {e}")

    total_time = time.time() - start_time
    final_tps = float(ticks) / max(1e-6, total_time)

    return {
        "ticks": int(ticks),
        "agents": int(agents),
        "alive": int(np.sum(sim.a["alive"])),
        "tps": final_tps,
        "elapsed": total_time,
        "report_file": str(out_path),
        "report_text": report_text,
        "png_maps": png_paths,
        "sim": sim,
        "continent_sizes": continent_sizes,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Thermobox Planet-scale Scenario Runner (Card PC)")
    parser.add_argument("--agents", type=int, default=100000, help="Initial agent count (default: 100000)")
    parser.add_argument("--ticks", type=int, default=100, help="Simulation ticks (default: 100)")
    parser.add_argument("--seed", type=int, default=1, help="RNG seed (default: 1)")
    parser.add_argument("--width", type=int, default=360, help="World width (default: 360)")
    parser.add_argument("--height", type=int, default=180, help="World height (default: 180)")
    parser.add_argument("--band", type=int, default=12, help="Founders per band (default: 12)")
    parser.add_argument("--flags", type=str, default="", help="Extra layer flags, comma list")
    parser.add_argument("--out", type=str, default=None, help="Output report path (default: reports/planet_<seed>)")
    parser.add_argument("--k", "--interval", dest="interval", type=int, default=10, help="Report interval in ticks")
    parser.add_argument("--png", action="store_true", default=False, help="Render PNG maps at the end")

    args = parser.parse_args(argv)

    run_planet(
        agents=args.agents,
        ticks=args.ticks,
        seed=args.seed,
        width=args.width,
        height=args.height,
        band=args.band,
        flags=args.flags,
        out=args.out,
        interval=args.interval,
        png=args.png,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
