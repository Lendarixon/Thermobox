"""Thermobox World Physics Layer: thermodynamics, agent body matter, and physical physiology.

Card D implementation:
- Owns ThermalField (T per cell)
- Owns Body state arrays (body_el, integrity, fuel, T_body, damage)
- Owns physiology parameters derived from agent genomes
- Generates or references physical ElementTable
- Hooks:
  - replace_metabolism() -> True
  - replace_toxicity() -> True
  - replace_death_rules() -> True
  - replace_reproduction() -> True
  - knowledge_inheritance_fraction() -> 0.0
  - cell_temperature(cells) -> T
  - heat_sink(cells, q) -> adds reaction heat
  - trait_multiplier('speed'/'strength'/'assim'/'metab', idx) -> enzyme efficiency
  - move_cost_multiplier(idx, x0, y0, x1, y1, load) -> thermal stress / insulation
- Exact mass conservation, matter-based reproduction, and death decay.
"""
from __future__ import annotations

from typing import Any
import numpy as np

from thermobox.contracts import (
    PROP_DIM,
    P_TOXICITY,
    P_DENSITY,
    P_HARDNESS,
    P_STABILITY,
    P_POWER,
    P_DEFENSE,
    P_ENERGY_YIELD,
    P_NUTRITION,
    G_ASSIM,
    G_METAB,
    G_LONGEV,
    G_FECUND,
    G_PERCEPT,
    G_SPEED,
    G_TOXRES,
    G_CARRY,
    N_GENES,
)
from thermobox.layers import Layer
from thermobox import genetics
from thermobox.physics.elements import generate_elements, ElementTable
from thermobox.physics.thermo import ThermalField, body_heat_exchange
from thermobox.physics.props import derive_properties, toxicity_against, toxicity_against_batch
from thermobox.physics.body import (
    init_body,
    new_body,
    body_mass,
    metabolize,
    ingest,
    Body,
)
from thermobox.physics.damage import (
    accumulate,
    integrity_from_damage,
    death_probability,
    draw_deaths,
    health,
)
from thermobox.physics.physiology import physiology, basal_cost_factor
from thermobox.physics.repro import can_reproduce, reproduce_matter, death_decay
from thermobox.physics.thermal_decide import thermal_comfort, _insulation_factor
from thermobox.physics.metrics import (
    closure,
    ClosureResult,
    energy_budget,
    temperature_stats,
    thermal_stress_deaths_share,
)


class PhysicsLayer(Layer):
    """World layer introducing fundamental physics: thermodynamics, body matter, and wear."""

    name = "physics"

    def __init__(self, sim, solar_flux: float = 0.0):
        super().__init__(sim)
        self.solar_flux = float(solar_flux)

        # 1. Element table (from sim.chem if present, else generated)
        if hasattr(self.sim, "chem") and getattr(self.sim.chem, "elements", None) is not None:
            self.elements = self.sim.chem.elements
        else:
            n_elements = getattr(self.sim.cfg, "n_elements", 10)
            seed = getattr(self.sim.cfg, "seed", 0)
            self.elements = generate_elements(n_elements, seed)
        self.n_elements = len(self.elements)

        # 2. ThermalField
        w = int(self.sim.cfg.width)
        h = int(self.sim.cfg.height)
        # Ecology already imports 4 energy/cell/tick of sunlight. Its unused
        # energy and chemical dissipation feed this field; do not add a second
        # default sun. sigma=4 gives a reduced-unit equilibrium near T=1.
        self.thermal_field = ThermalField(width=w, height=h, rng=self.sim.rng,
                                          sigma=float(self.sim.eco.sunlight))

        # 3. Agent body container adhering to CONTRACT
        max_agents = int(self.sim.cfg.max_agents)
        self.body = init_body(max_agents, self.n_elements)

        # Expose SoA arrays directly as attributes
        self.body_el = self.body.body_el
        self.integrity = self.body.integrity
        self.fuel = self.body.fuel
        self.T_body = self.body.T_body
        self.damage = self.body.damage

        # 4. Physiology parameters
        self.physio = physiology(self.sim.a["genome"])

        # 5. Tracking and bookkeeping
        self.deaths_causes_window: list[str] = []
        self.deaths_causes_total: list[str] = []

        self._mass_influx = 0.0
        self._mass_efflux = 0.0
        self._initial_body_mass = 0.0
        self._initial_stored_energy = 0.0

        self._cumulative_solar_in = 0.0
        self._cumulative_radiation_out = 0.0
        self._cumulative_reaction_heat = 0.0
        self._cumulative_fuel_in = 0.0
        self._cumulative_work_out = 0.0
        self._cumulative_catabolic_energy = 0.0
        self._cumulative_matter_heat = 0.0
        self.heat_flows = dict(core=0.0, metabolism=0.0, repair=0.0, growth=0.0, death=0.0, birth=0.0)
        self._core_heat_checkpoint = float(self.sim.energy_heat)
        self._core_reaction_heat = 0.0
        self._compound_caps = []

        self.previous_energy = np.zeros(max_agents, dtype=np.float32)

    def on_init(self):
        """Called upon sim initialization to establish thermal capacity and body states."""
        self.thermal_field.heat_capacity = self._environment_capacity().reshape(
            self.thermal_field.T.shape)

        # Initialize body composition for currently alive agents
        alive = np.flatnonzero(self.sim.a["alive"])
        template = np.ones(self.n_elements, dtype=np.float32) / self.n_elements
        base_mass = float(np.sum(self.elements.mass))
        mass0 = base_mass

        for i in alive:
            fuel0 = float(self.sim.a["energy"][i])
            cell_idx = self._cell(int(i))
            t_cell = self.thermal_field.T_at(cell_idx)
            new_body(
                self.body,
                int(i),
                self.elements,
                mass0=mass0,
                template_fractions=template,
                fuel0=fuel0,
                T_body=t_cell,
            )

        # Refresh physiology and baseline accounting
        self.physio = physiology(self.sim.a["genome"])
        self._initial_body_mass = self.mass_total()
        self._mass_influx = 0.0
        self._mass_efflux = 0.0

        fuel_tot = float(np.sum(self.body.fuel[alive], dtype=np.float64)) if len(alive) > 0 else 0.0
        heat_cells = float(np.sum(self.thermal_field.T * self.thermal_field.heat_capacity))
        body_heat = float(np.sum(self.body.body_el[alive].astype(np.float64)
                                * self.elements.cp * self.body.T_body[alive, None]))
        self._initial_stored_energy = fuel_tot + heat_cells + body_heat + self.sim._chemical_energy()
        self._cumulative_reaction_heat = 0.0

        self.previous_energy = self.sim.a["energy"].copy()

        self.register_initial_mass(self._initial_body_mass)
        self._total_capacity_checkpoint = self._total_capacity()

    def register_initial_mass(self, mass):
        """Register only this layer's initial matter, never reset ledger drift."""
        self.sim._mass_initial += float(mass)

    def _environment_capacity(self):
        """Minerals + biomass + waste + cargo, in mass*cp units, per cell.

        Cargo shares its current cell temperature. Subcell advective heat is
        unresolved: capacity remapping preserves cell energy (see tuning note).
        """
        eco, chem = self.sim.eco, self.sim.chem
        for cid in range(len(self._compound_caps), chem.n_compounds):
            atoms, _ = chem.graph(cid)
            self._compound_caps.append(float(np.sum(
                chem.elem_mass[list(atoms)].astype(np.float64) * self.elements.cp[list(atoms)])))
        caps = np.asarray(self._compound_caps)
        result = eco.stock.astype(np.float64) @ (chem.elem_mass.astype(np.float64) * self.elements.cp)
        result += eco.bio.astype(np.float64) @ caps[eco.bio_cids]
        valid = eco.waste_cid >= 0
        result += np.sum(np.where(valid, eco.waste_qty * caps[np.maximum(eco.waste_cid, 0)], 0), axis=1)
        valid = self.sim.a['inv_cid'] >= 0
        cargo = np.sum(np.where(valid, self.sim.a['inv_qty'] * caps[np.maximum(self.sim.a['inv_cid'], 0)], 0), axis=1)
        cells = self.sim.a['y'].astype(int) * self.sim.cfg.width + self.sim.a['x']
        np.add.at(result, cells, cargo)
        # A finite stationary substrate, one heat-capacity unit/cell.
        return result + 1.0

    def _total_capacity(self):
        return float(np.sum(self._environment_capacity()) + np.sum(
            self.body.body_el.astype(np.float64) * self.elements.cp))

    def _refresh_capacity(self):
        field = self.thermal_field
        heat = field.T * field.heat_capacity
        field.heat_capacity = self._environment_capacity().reshape(field.T.shape)
        field.T = heat / field.heat_capacity

    def before_step(self):
        self._total_capacity_checkpoint = self._total_capacity()

    def _cell(self, i: int) -> int:
        """Helper to get cell index for agent row i."""
        return int(self.sim.a["y"][i]) * int(self.sim.cfg.width) + int(self.sim.a["x"][i])

    # --- Hook implementations ---------------------------------------------

    def replace_metabolism(self) -> bool:
        """Skip built-in metabolism energy drain; PhysicsLayer handles it in after_step."""
        return True

    def replace_toxicity(self) -> bool:
        """Skip built-in toxin damage; PhysicsLayer computes reactive toxicity against body."""
        return True

    def replace_death_rules(self) -> bool:
        """Skip built-in age/starve/toxin death checks; PhysicsLayer manages wear & hazard."""
        return True

    def replace_reproduction(self) -> bool:
        """Skip built-in reproduction block; PhysicsLayer performs matter-based transfer."""
        return True

    def knowledge_inheritance_fraction(self) -> float:
        """Physical rule: no automatic knowledge transmission without information channels."""
        return 0.0

    def cell_temperature(self, cells) -> np.ndarray:
        """Return array of cell temperatures from the thermal field."""
        c_arr = np.atleast_1d(np.asarray(cells, dtype=np.int64))
        return np.array([self.thermal_field.T_at(int(c)) for c in c_arr], dtype=np.float32)

    def heat_sink(self, cell_array, q_array):
        """Called when heat is released into cells (e.g. exothermic reactions)."""
        cells = np.atleast_1d(np.asarray(cell_array, dtype=np.int64))
        qs = np.atleast_1d(np.asarray(q_array, dtype=np.float64))
        total_q = 0.0
        for c, q in zip(cells, qs):
            self.thermal_field.add_heat(int(c), float(q))
            total_q += float(q)
        self._cumulative_reaction_heat += total_q
        self._core_reaction_heat += total_q

    def trait_multiplier(self, name: str, idx) -> np.ndarray:
        """Arrhenius enzyme performance relative to T_opt: cold and heat slow agents."""
        idx_arr = np.atleast_1d(np.asarray(idx, dtype=np.intp))
        n = len(idx_arr)
        if n == 0:
            return np.ones(0, dtype=np.float32)

        if name in ("speed", "strength", "assim", "metab"):
            tb = self.body.T_body[idx_arr]
            t_opt = self.physio["T_opt"][idx_arr]
            t_width = self.physio["T_width"][idx_arr]
            enz = self.physio["enzyme_eff"][idx_arr]
            comfort = thermal_comfort(tb, t_opt, t_width)
            mult = enz * comfort
            return np.maximum(0.01, mult).astype(np.float32)

        return np.ones(n, dtype=np.float32)

    def move_cost_multiplier(self, idx, x0, y0, x1, y1, load) -> np.ndarray:
        """Thermal stress increases locomotion cost; carried insulation buffers it."""
        idx_arr = np.atleast_1d(np.asarray(idx, dtype=np.intp))
        n = len(idx_arr)
        if n == 0:
            return np.ones(0, dtype=np.float32)

        w = int(self.sim.cfg.width)
        cells_target = np.atleast_1d(np.asarray(y1, dtype=np.intp) * w + np.asarray(x1, dtype=np.intp))
        if len(cells_target) == 1 and n > 1:
            cells_target = np.repeat(cells_target, n)

        t_env = np.array([self.thermal_field.T_at(int(c)) for c in cells_target], dtype=np.float32)

        t_opt = self.physio["T_opt"][idx_arr]
        t_width = np.maximum(1e-4, self.physio["T_width"][idx_arr])

        stress = ((t_env - t_opt) / t_width) ** 2
        load_arr = np.atleast_1d(np.asarray(load, dtype=np.float32))
        if len(load_arr) == 1 and n > 1:
            load_arr = np.repeat(load_arr, n)

        ins = np.zeros(n, dtype=np.float32)

        for k, i in enumerate(idx_arr):
            if load_arr[k] > 0.0 and hasattr(self.sim, "chem"):
                cid = int(self.sim.a["inv_cid"][i, 0])
                if cid >= 0:
                    props = self.sim.chem.properties(cid)
                    ins[k] = float(_insulation_factor(props))
                else:
                    ins[k] = 0.2
            elif load_arr[k] > 0.0:
                ins[k] = 0.2

        mult = 1.0 + 0.1 * stress * (1.0 - 0.5 * ins)
        res = np.maximum(0.1, mult).astype(np.float32)
        if np.ndim(idx) == 0:
            return res[0]
        return res

    def on_death(self, idx):
        """Matter decay upon death: return all body elements to cell stock, fuel to heat."""
        idx_arr = np.atleast_1d(np.asarray(idx, dtype=np.intp))
        for r in idx_arr:
            m_before = float(np.sum(self.body.body_el[r].astype(np.float64)))
            if self.body.integrity[r] > 0 or m_before > 0:
                sensible = float(np.dot(self.body.body_el[r], self.elements.cp)) * float(self.body.T_body[r])
                waste_el, heat = death_decay(self.body, int(r), self.elements)
                m_after = float(np.sum(self.body.body_el[r].astype(np.float64)))
                cell = self._cell(int(r))
                if hasattr(self.sim, "eco") and hasattr(self.sim.eco, "stock"):
                    self.sim.eco.stock[cell, :] += waste_el / self.sim.chem.elem_mass
                self._mass_efflux += max(0.0, m_before - m_after)
                self.thermal_field.add_heat(cell, sensible)
                # Sim._die already dissipates the synchronized energy scalar.

    # --- Step lifecycle ----------------------------------------------------

    def after_step(self):
        """Execute physics loop: thermal field, metabolism, toxicity, wear, deaths, births."""
        dt = 1.0

        # 1. Core chemical losses are thermal input, including unused sunlight.
        # Reactions already delivered through heat_sink are excluded here.
        core_heat = float(self.sim.energy_heat) - self._core_heat_checkpoint
        self.heat_flows['core'] += core_heat
        diffuse_heat = core_heat - self._core_reaction_heat
        field = self.thermal_field
        field.T += diffuse_heat / field.T.size / field.heat_capacity
        self._core_reaction_heat = 0.0
        # Element conservation makes the *global* capacity change the sensible
        # heat of actual imported mineral matter, not recycling/transport.
        # Boundary minerals enter at T=1. This is an explicit open boundary.
        matter_heat = self._total_capacity() - self._total_capacity_checkpoint
        self._cumulative_matter_heat += matter_heat
        self._refresh_capacity()
        field.T += matter_heat / field.T.size / field.heat_capacity
        field_res = self.thermal_field.step(
            dt=dt,
            solar_flux=self.solar_flux,
        )
        self._cumulative_solar_in = float(self.sim.eco.energy_in_total) + (
            getattr(self, '_extra_solar_in', 0.0) + field_res['solar_in'])
        self._extra_solar_in = self._cumulative_solar_in - float(self.sim.eco.energy_in_total)
        self._cumulative_radiation_out += field_res["radiation_out"]

        alive = np.flatnonzero(self.sim.a["alive"])
        if len(alive) == 0:
            self._core_heat_checkpoint = float(self.sim.energy_heat)
            return

        # Ensure any newly alive agents (e.g. players) have valid bodies
        template = np.ones(self.n_elements, dtype=np.float32) / self.n_elements
        base_mass = float(np.sum(self.elements.mass))
        for r in alive:
            if self.body.mass0[r] <= 0.0 and np.sum(self.body.body_el[r]) <= 0.0:
                cell = self._cell(int(r))
                stock = self.sim.eco.stock[cell] * self.sim.chem.elem_mass
                # External actors must build bodies from existing minerals.
                mass = min(base_mass, float(np.sum(stock)))
                fractions = stock / max(float(np.sum(stock)), 1e-30)
                new_body(
                    self.body,
                    int(r),
                    self.elements,
                    mass0=mass,
                    template_fractions=fractions,
                    fuel0=float(self.sim.a["energy"][r]),
                    T_body=self.thermal_field.T_at(self._cell(int(r))),
                )
                self.sim.eco.stock[cell] -= self.body.body_el[r] / self.sim.chem.elem_mass
                sensible = float(np.dot(self.body.body_el[r], self.elements.cp)) * float(self.body.T_body[r])
                self.thermal_field.add_heat(cell, -sensible)
                self._mass_influx += float(np.sum(self.body.body_el[r]))

        # 2. Ingestion matter accounting & fuel synchronization
        # When sim._consume credits energy to an agent, convert matter accounting
        for r in alive:
            sim_e = float(self.sim.a["energy"][r])
            fuel_change = sim_e - float(self.body.fuel[r])
            self._cumulative_fuel_in += max(0.0, fuel_change)
            self._cumulative_work_out += max(0.0, -fuel_change)
            if fuel_change > 0:
                dE = sim_e - float(self.body.fuel[r])
                if dE > 0:
                    self.body.fuel[r] = sim_e
                    # Ingestion matter transfer:
                    # Food atoms were emitted to eco.stock by sim._consume.
                    # Structural assimilation transfers incorporable matter to body_el.
                    cell = self._cell(int(r))
                    if hasattr(self.sim, "eco") and hasattr(self.sim.eco, "stock"):
                        stock_mass = self.sim.eco.stock[cell] * self.sim.chem.elem_mass
                        avail = float(np.sum(stock_mass))
                        dM = min(avail * 0.5, dE * float(self.physio['assim_eff'][r]),
                                 max(0.0, 2 * base_mass - float(np.sum(self.body.body_el[r]))))
                        if avail > dM and dM > 0:
                            frac_stock = stock_mass / max(1e-6, avail)
                            transfer = dM * frac_stock
                            self.sim.eco.stock[cell] -= transfer / self.sim.chem.elem_mass
                            m_before = float(np.sum(self.body.body_el[r].astype(np.float64)))
                            cap_before = float(np.dot(self.body.body_el[r], self.elements.cp))
                            incoming_cap = float(np.dot(transfer, self.elements.cp))
                            incoming_heat = incoming_cap * self.thermal_field.T_at(cell)
                            old_body_heat = cap_before * float(self.body.T_body[r])
                            self.body.body_el[r] += transfer
                            cap_after = float(np.dot(self.body.body_el[r], self.elements.cp))
                            if cap_after > 0.0:
                                self.body.T_body[r] = (old_body_heat + incoming_heat) / cap_after
                            self.thermal_field.add_heat(cell, -incoming_heat)
                            m_after = float(np.sum(self.body.body_el[r].astype(np.float64)))
                            self._mass_influx += max(0.0, m_after - m_before)
                            # Irreversible assembly costs 0.1 energy/mass. Fuel
                            # already paid for eating; this pays mineral growth.
                            growth_cost = self.sim._pay(int(r), 0.1 * (m_after - m_before))
                            self.body.fuel[r] = self.sim.a['energy'][r]
                            self.thermal_field.add_heat(cell, growth_cost)
                            self.heat_flows['growth'] += growth_cost
            else:
                self.body.fuel[r] = max(0.0, sim_e)

        # 3. Toxicity evaluation
        toxic_loads = np.zeros(len(alive), dtype=np.float32)
        t_env_vec = np.array([self.thermal_field.T_at(self._cell(int(r))) for r in alive], dtype=np.float32)

        cells = self.sim.a['y'][alive].astype(int) * self.sim.cfg.width + self.sim.a['x'][alive]
        eco = self.sim.eco
        # Dose is concentration times exposed surface/body mass, not absolute
        # molecules in the entire cell. Intrinsic susceptibility is unchanged.
        environment_mass = eco.stock.astype(np.float64) @ self.sim.chem.elem_mass
        environment_mass += eco.bio.astype(np.float64) @ eco.bio_mass
        for cid in np.unique(eco.waste_cid):
            if cid < 0:
                continue
            qty = np.sum(np.where(eco.waste_cid == cid, eco.waste_qty, 0), axis=1)
            environment_mass += qty * self.sim.chem.mass(int(cid))
        for cid in np.unique(eco.waste_cid[cells]):
            if cid < 0:
                continue
            qty = np.sum(np.where(eco.waste_cid[cells] == cid, eco.waste_qty[cells], 0), axis=1)
            exposed = np.flatnonzero(qty > 0)
            atoms, bonds = self.sim.chem.graph(int(cid))
            susceptibility = toxicity_against_batch(self.body.body_el[alive[exposed]], atoms, bonds, self.elements)
            toxic_loads[exposed] += (susceptibility * qty[exposed] * self.sim.chem.mass(int(cid))
                                    / np.maximum(environment_mass[cells[exposed]], 1e-6))
        toxic_loads *= np.maximum(body_mass(self.body, alive), 1e-6) ** (-1/3)
        self._last_toxic_load = toxic_loads.copy()

        # 4. Metabolism
        mass_before_metab = float(np.sum(self.body.body_el[alive].astype(np.float64)))
        metab_res = metabolize(
            body=self.body,
            rows=alive,
            T_env=t_env_vec,
            dt=1.0,
            phys=self.physio,
            el=self.elements,
            heat_exchange_k=0.0,
            k0=0.005,
            dissipation_fraction=1.0,
            structural_energy_per_mass=0.0,
        )
        mass_after_metab = float(np.sum(self.body.body_el[alive].astype(np.float64)))
        self._mass_efflux += max(0.0, mass_before_metab - mass_after_metab)
        self._cumulative_work_out += float(np.sum(metab_res.useful_work))
        self._cumulative_catabolic_energy += float(np.sum(metab_res.catabolic_energy))
        self.heat_flows['metabolism'] += float(np.sum(metab_res.heat))

        for k, r in enumerate(alive):
            cell = self._cell(int(r))
            q = float(metab_res.heat[k] + metab_res.waste_heat[k])
            cap_body = float(np.dot(self.body.body_el[r], self.elements.cp))
            cap_cell = float(self.thermal_field.heat_capacity.ravel()[cell])
            mass = float(np.sum(self.body.body_el[r]))
            if cap_body > 0.0 and mass > 0.0:
                old_t = float(self.body.T_body[r])
                new_t, _ = body_heat_exchange(
                    old_t + float(metab_res.heat[k]) / cap_body,
                    self.thermal_field.T_at(cell), mass, dt,
                    float(self.physio["surface_k"][r]), cp=cap_body / mass,
                    env_heat_capacity=cap_cell)
                self.body.T_body[r] = new_t
                q += cap_body * (old_t - float(self.body.T_body[r]))
            self.thermal_field.add_heat(cell, q)
            fuel_burned = float(metab_res.heat[k] + metab_res.useful_work[k] - metab_res.catabolic_energy[k])
            self.sim.energy_heat += fuel_burned

            waste = metab_res.waste_el[k]
            if hasattr(self.sim, "eco") and hasattr(self.sim.eco, "stock"):
                self.sim.eco.stock[cell, :] += waste / self.sim.chem.elem_mass

        # Keep sim.a['energy'] strictly synchronised with fuel
        self.sim.a["energy"][alive] = self.body.fuel[alive]

        # 5. Damage accumulation and repair
        m_alive = body_mass(self.body, alive)
        metabolic_rates = np.asarray(metab_res.heat) + np.asarray(metab_res.useful_work)
        repair_avail = np.minimum(self.body.fuel[alive], metabolic_rates * 1.5)

        damage_res = accumulate(
            damage=self.body.damage,
            rows=alive,
            dt=1.0,
            T_body=self.body.T_body[alive],
            T_opt=self.physio["T_opt"][alive],
            T_width=self.physio["T_width"][alive],
            toxic_load=toxic_loads,
            metabolic_rate=metabolic_rates,
            repair_eff=self.physio["repair_eff"][alive],
            available_energy=repair_avail,
        )

        # Repair cost drawn from fuel; dissipated heat to thermal field
        self.body.fuel[alive] = np.maximum(0.0, self.body.fuel[alive] - damage_res.repair_cost)
        self.sim.a["energy"][alive] = self.body.fuel[alive]
        for k, r in enumerate(alive):
            cell = self._cell(int(r))
            q_rep = float(damage_res.heat[k])
            self.thermal_field.add_heat(cell, q_rep)
            self.sim.energy_heat += q_rep
            self.heat_flows['repair'] += q_rep

        # Health derived smoothly from integrity and damage
        self.sim.a["health"][alive] = health(self.body.damage[alive], self.body.integrity[alive])

        # 6. Deaths via starvation and damage hazard
        deaths_to_kill: list[tuple[int, str]] = []
        for k, r in enumerate(alive):
            if self.body.fuel[r] <= 0.0 and self.body.integrity[r] < 0.2:
                deaths_to_kill.append((int(r), "starve"))
            elif metab_res.dead_mask[k]:
                deaths_to_kill.append((int(r), "starve"))
            else:
                prob = death_probability(self.body.damage[r], dt=1.0)
                if self.sim.rng.random() < prob:
                    t_dist = abs(float(self.body.T_body[r]) - float(self.physio["T_opt"][r])) / max(
                        1e-4, float(self.physio["T_width"][r])
                    )
                    d_thermal = 0.05 * (t_dist ** 2)
                    d_toxic = 0.10 * toxic_loads[k]
                    d_baseline = 0.005 * metabolic_rates[k]
                    if d_thermal >= d_toxic and d_thermal >= d_baseline:
                        cause = "thermal"
                    elif d_toxic >= d_baseline:
                        cause = "toxin"
                    else:
                        cause = "age"
                    deaths_to_kill.append((int(r), cause))

        for r, cause in deaths_to_kill:
            if self.sim.a["alive"][r]:
                heat_before_death = float(self.sim.energy_heat)
                cell = self._cell(r)
                self.deaths_causes_window.append(cause)
                self.deaths_causes_total.append(cause)
                self.sim.kill(r, cause=cause)
                # Inventory overflow during _die also mineralizes chemical
                # exergy. Capture that measured flow as well as residual fuel.
                death_heat = float(self.sim.energy_heat) - heat_before_death
                self.thermal_field.add_heat(cell, death_heat)
                self.heat_flows['death'] += death_heat

        # 7. Matter-based reproduction
        alive = np.flatnonzero(self.sim.a["alive"])
        free_slots = [j for j in np.flatnonzero(~self.sim.a["alive"] & ~self.sim.a["is_player"])]
        if free_slots and len(alive) > 0:
            for i in alive:
                if not free_slots or int(np.sum(self.sim.a["alive"])) >= self.sim.active_limit:
                    break
                if not can_reproduce(self.body, int(i), self.elements, min_mass_factor=0.85):
                    continue
                if self.body.fuel[i] < 35.0:
                    continue
                fec = float(self.physio["fecundity"][i])
                if self.sim.rng.random() >= 0.05 * fec:
                    continue

                cell = self._cell(int(i))
                candidates = [j for j in alive if j != i and self._cell(int(j)) == cell]
                mate = None
                for layer in getattr(self.sim, "layers", []):
                    if layer is not self:
                        choice = layer.choose_mate(int(i), candidates)
                        if choice is not None:
                            mate = None if choice == -1 else int(choice)
                            break
                else:
                    if candidates:
                        mate = int(candidates[0])

                child = int(free_slots.pop(0))
                m_p_before = float(np.sum(self.body.body_el[int(i)].astype(np.float64)))
                m_c_before = float(np.sum(self.body.body_el[child].astype(np.float64)))
                heat = reproduce_matter(
                    self.body,
                    parent_row=int(i),
                    child_row=child,
                    endowment_fraction=0.3,
                    rng=self.sim.rng,
                )
                m_p_after = float(np.sum(self.body.body_el[int(i)].astype(np.float64)))
                m_c_after = float(np.sum(self.body.body_el[child].astype(np.float64)))
                delta_repro = (m_p_after + m_c_after) - (m_p_before + m_c_before)
                if delta_repro > 0:
                    self._mass_influx += delta_repro
                elif delta_repro < 0:
                    self._mass_efflux += (-delta_repro)

                self.thermal_field.add_heat(cell, heat)
                self.sim.energy_heat += float(heat)
                self.heat_flows['birth'] += float(heat)

                # Initialize child fields in sim.a
                self.sim.a["alive"][child] = True
                new_id = int(np.max(self.sim.a["id"])) + 1
                self.sim.a["id"][child] = new_id
                self.sim.a["born"][child] = self.sim.tick
                self.sim.a["parent"][child] = int(self.sim.a["id"][i])
                self.sim.a["x"][child] = self.sim.a["x"][i]
                self.sim.a["y"][child] = self.sim.a["y"][i]
                self.sim.a["health"][child] = 1.0
                self.sim.a["energy"][child] = float(self.body.fuel[child])
                self.sim.a["energy"][i] = float(self.body.fuel[i])
                self.sim.a["wealth_peak"][child] = self.sim.a["energy"][child]

                # Heritable genome crossover / mutation
                if mate is None:
                    child_genome = genetics.mutate(
                        self.sim.a["genome"][i], self.sim.rng, genetics.ASEXUAL_MUTATION_RATE
                    )
                else:
                    child_genome = genetics.mutate(
                        genetics.crossover(self.sim.a["genome"][i], self.sim.a["genome"][mate], self.sim.rng),
                        self.sim.rng,
                    )
                for key in ("l2_w", "l2_b", "sat", "age_ticks", "kills", "last_action",
                            "is_player", "m_hops", "m_stamp", "inv_qty", "inv_age"):
                    self.sim.a[key][child] = 0
                for key in ("inv_cid", "m_src", "attacked_by"):
                    self.sim.a[key][child] = -1
                self.sim.a["genome"][child] = child_genome

                # Update child physiology
                c_phys = physiology(child_genome.reshape(1, -1))
                for k, v in c_phys.items():
                    self.physio[k][child] = v[0]

                # Strictly NO automatic knowledge inheritance
                self.sim.a["m_kind"][child, :] = 0
                self.sim.a["m_conf"][child, :] = 0.0
                self.sim.a["m_subj"][child, :] = 0
                self.sim.a["m_val"][child, :] = 0.0

                self.sim.births += 1
                self.sim._window_births += 1
                father = -1 if mate is None else int(mate)
                for layer in getattr(self.sim, "layers", []):
                    layer.on_birth(int(child), int(i), father)
                self.sim._event("birth", child, dict(parent=int(self.sim.a["id"][i])))

        self.previous_energy = self.sim.a["energy"].copy()
        self._refresh_capacity()
        self._core_heat_checkpoint = float(self.sim.energy_heat)

    # --- Accounting and Metrics -------------------------------------------

    def mass_total(self) -> float:
        """Total element mass held in living bodies, integrated into ledger."""
        alive = np.flatnonzero(self.sim.a["alive"])
        if len(alive) == 0:
            return 0.0
        return float(np.sum(self.body.body_el[alive].astype(np.float64)))

    def closure(self) -> ClosureResult:
        """Return mass conservation closure for the layer."""
        curr = self.mass_total()
        return closure(self._initial_body_mass, curr, self._mass_influx, self._mass_efflux)

    def metrics(self) -> dict[str, float]:
        """Physics metrics summary."""
        alive = np.flatnonzero(self.sim.a["alive"])
        t_mean = float(np.mean(self.thermal_field.T))
        t_min = float(np.min(self.thermal_field.T))
        t_max = float(np.max(self.thermal_field.T))

        if len(alive) > 0:
            m_mean = float(np.mean(body_mass(self.body, alive)))
            integ_mean = float(np.mean(self.body.integrity[alive]))
            dam_mean = float(np.mean(self.body.damage[alive]))
            fuel_tot = float(np.sum(self.body.fuel[alive], dtype=np.float64))
        else:
            m_mean = 0.0
            integ_mean = 0.0
            dam_mean = 0.0
            fuel_tot = 0.0

        heat_cells = float(np.sum(self.thermal_field.T * self.thermal_field.heat_capacity))
        heat_cells += float(np.sum(self.body.body_el[alive].astype(np.float64)
                                   * self.elements.cp * self.body.T_body[alive, None]))
        eb = energy_budget(
            fuel_total=float(np.sum(self.sim.a['energy'], dtype=np.float64)) + self.sim._chemical_energy(),
            heat_total_cells=heat_cells,
            solar_in=self._cumulative_solar_in,
            radiated_out=self._cumulative_radiation_out,
            chem_released=self._cumulative_matter_heat,
            initial_energy=self._initial_stored_energy,
            work_out=0.0,
        )

        death_share = self.deaths_causes_total.count('thermal') / max(1, self.sim.deaths)

        res = {
            "phys_T_mean": t_mean,
            "phys_T_min": t_min,
            "phys_T_max": t_max,
            "phys_body_mass_mean": m_mean,
            "phys_integrity_mean": integ_mean,
            "phys_damage_mean": dam_mean,
            "phys_heat_budget_residual": float(eb.residual),
            "phys_heat_budget_relative": float(eb.residual / max(1.0, self._cumulative_solar_in,
                                                               self._cumulative_radiation_out)),
            "thermal_stress_deaths_share": death_share,
            "phys_thermal_stress_deaths_share": death_share,
        }
        if hasattr(self.sim, "ledger"):
            ledger = self.sim.ledger()
            res["mass_total"] = float(ledger["mass_total"])
            res["mass_drift"] = float(ledger["mass_drift"])
        return res

    # --- Persistence -------------------------------------------------------

    def state_dict(self) -> dict[str, Any]:
        """Save physical state arrays for Sim.save / checkpointing."""
        return {
            "thermal_field_T": self.thermal_field.T.copy(),
            "thermal_field_albedo": self.thermal_field.albedo.copy(),
            "thermal_field_heat_capacity": self.thermal_field.heat_capacity.copy(),
            "body_el": self.body.body_el.copy(),
            "integrity": self.body.integrity.copy(),
            "fuel": self.body.fuel.copy(),
            "T_body": self.body.T_body.copy(),
            "damage": self.body.damage.copy(),
            "mass0": self.body.mass0.copy(),
            "physio": {k: v.copy() for k, v in self.physio.items()},
            "mass_influx": self._mass_influx,
            "mass_efflux": self._mass_efflux,
            "initial_body_mass": self._initial_body_mass,
            "cumulative_solar_in": self._cumulative_solar_in,
            "cumulative_radiation_out": self._cumulative_radiation_out,
            "cumulative_reaction_heat": self._cumulative_reaction_heat,
            "initial_stored_energy": self._initial_stored_energy,
            "cumulative_fuel_in": self._cumulative_fuel_in,
            "cumulative_work_out": self._cumulative_work_out,
            "cumulative_catabolic_energy": self._cumulative_catabolic_energy,
            "cumulative_matter_heat": self._cumulative_matter_heat,
            "core_heat_checkpoint": self._core_heat_checkpoint,
            "core_reaction_heat": self._core_reaction_heat,
            "total_capacity_checkpoint": self._total_capacity_checkpoint,
            "extra_solar_in": getattr(self, '_extra_solar_in', 0.0),
            "heat_flows": self.heat_flows.copy(),
            "previous_energy": self.previous_energy.copy(),
            "pending_reaction_heat": self.thermal_field._pending_reaction_heat,
            "solar_flux": self.solar_flux,
            "sigma": self.thermal_field.sigma,
            "k_cond": self.thermal_field.k_cond,
            "deaths_causes_window": list(self.deaths_causes_window),
            "deaths_causes_total": list(self.deaths_causes_total),
        }

    def load_state_dict(self, d: dict[str, Any]):
        """Load physical state arrays from checkpoint dictionary."""
        self.thermal_field.T = d["thermal_field_T"].copy()
        self.thermal_field.albedo = d["thermal_field_albedo"].copy()
        self.thermal_field.heat_capacity = d["thermal_field_heat_capacity"].copy()
        self.body.body_el = d["body_el"].copy()
        self.body.integrity = d["integrity"].copy()
        self.body.fuel = d["fuel"].copy()
        self.body.T_body = d["T_body"].copy()
        self.body.damage = d["damage"].copy()
        self.body.mass0 = d["mass0"].copy()
        self.body_el = self.body.body_el
        self.integrity = self.body.integrity
        self.fuel = self.body.fuel
        self.T_body = self.body.T_body
        self.damage = self.body.damage
        self.physio = {k: v.copy() for k, v in d["physio"].items()}
        self._mass_influx = float(d["mass_influx"])
        self._mass_efflux = float(d["mass_efflux"])
        self._initial_body_mass = float(d["initial_body_mass"])
        self._cumulative_solar_in = float(d["cumulative_solar_in"])
        self._cumulative_radiation_out = float(d["cumulative_radiation_out"])
        self._cumulative_reaction_heat = float(d["cumulative_reaction_heat"])
        self._initial_stored_energy = float(d.get("initial_stored_energy", 0.0))
        self._cumulative_fuel_in = float(d.get("cumulative_fuel_in", 0.0))
        self._cumulative_work_out = float(d.get("cumulative_work_out", 0.0))
        self._cumulative_catabolic_energy = float(d.get("cumulative_catabolic_energy", 0.0))
        self._cumulative_matter_heat = float(d.get('cumulative_matter_heat', 0.0))
        self._core_heat_checkpoint = float(d.get('core_heat_checkpoint', self.sim.energy_heat))
        self._core_reaction_heat = float(d.get('core_reaction_heat', 0.0))
        self._total_capacity_checkpoint = float(d.get('total_capacity_checkpoint', self._total_capacity()))
        self._extra_solar_in = float(d.get('extra_solar_in', 0.0))
        self.heat_flows = dict(d.get('heat_flows', self.heat_flows))
        self.thermal_field._pending_reaction_heat = float(d.get("pending_reaction_heat", 0.0))
        self.solar_flux = float(d.get("solar_flux", self.solar_flux))
        self.thermal_field.sigma = float(d.get("sigma", self.thermal_field.sigma))
        self.thermal_field.k_cond = float(d.get("k_cond", self.thermal_field.k_cond))
        self.deaths_causes_window = list(d["deaths_causes_window"])
        self.deaths_causes_total = list(d["deaths_causes_total"])
        self.previous_energy = d.get("previous_energy", self.sim.a["energy"]).copy()
