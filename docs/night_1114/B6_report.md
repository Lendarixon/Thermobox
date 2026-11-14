# B6 Report — Agent-made fire in `blocks` mode

## Причина отсутствия огня (диагноз)
1. **`APPLY_HEAT`** (`thermobox/blocks.py`): делил энергию агента на всю массу слота в клетке (`m_tot = qty * mass`). При `parcel_moles ≈ 1332.11 mol/parcel` (`~61.4 kg` на парсел для `food_cid`) нагрев составлял единицы-десятки кельвин, что недостаточно для зажигания.
2. **`MatterDepositState.step_combustion_and_cooling`** (`thermobox/blocks.py`): искал реакции только среди уже отложенных в клетке веществ без атмосферного окислителя (`sim.chem.ox_cid` / `climate_state.gas_mol[..., "O2"]`) и проверял порог `t_mean * K_B * 3.0 < rxn.barrier` вместо закона скорости Эйринга из `thermobox/fire.py`.

## Что изменено
- `thermobox/blocks.py`:
  - Строки 51–73: импортированы `G_CARRY`, `genetics`, `thermobox.climate` (`_compound_gas_name`, `_gas_name_to_cid`, `fire_route`), `thermobox.fire` (`cp_from_atoms`, `eyring_rate`, `parcel_ignition`), `thermobox.planet_gen.T_REF_K`.
  - Строки 581–686 (`MatterDepositState.step_combustion_and_cooling`): переведена на закон скорости Эйринга `fire.eyring_rate(T_slot_K, Ea)` с порогом $\ge 1\text{ mol/tick}$ и маршрутом окисления `climate.fire_route(chem, cid_s, ox_cid)` с расходом `O2` из `climate_state.gas_mol` (с учётом `body_boundary` при подключённом `MatterLayer`); тепло реакции `-dH * burn_mol` нагревает продукты через `fire.cp_from_atoms`, продукты и непрогоревшее остаются в клетке.
  - Строка 930 (`BlockVM.run_batch`): сохраняется ссылка `matter._sim = sim` для доступа к `climate_state` и `eco.parcel_moles`.
  - Строки 1181–1250 (`APPLY_HEAT`): масса ограничена подъёмной массой агента (`G_CARRY` и `BODY_MASS_KG`); для горючих соединений (`fire_route`) размер горячей частицы определяется через `fire.parcel_ignition(..., dt_s=1.0)` (1 с — единица времени частоты Эйринга $\text{s}^{-1}$), отщепляется в отдельный свободный слот клетки с собственной температурой, с сохранением массы и энергии.
- `tests/test_blocks_sim.py`:
  - Строки 193–269: добавлены `test_hot_parcel_split_conserves_mass_and_energy` и `test_agent_made_fire_via_eyring_and_oxidant`.

## Проверки
1. `.\venv\Scripts\python.exe -m pytest -q tests/test_blocks.py tests/test_blocks_sim.py`
   - Вывод: `20 passed in 1.45s`
2. 300-тиковый прогон `WorldSession(seed=1, size="small", flags="matter_effects,modifiers,diurnal,climate")` с `blocks=True`:
   - Вывод: `300 ticks in 15.04s`, `heat_calls: 54`, `combustions: 0`, `hot_cells: 0`, `deposited_cells: 38`, `deposited_mass: 6188.21`, `mass_drift: -1.06e-12`. (В спонтанной эволюции за 300 тиков редкие `APPLY_HEAT` попадали на негорючие минералы/инвентарь или мелкие кучи, которые `MatterLayer.after_step` подбирал до конца тика; при целенаправленном нагреве топлива агентом в `test_agent_made_fire_via_eyring_and_oxidant` за 5 тиков `combustions > 0`, без нагрева `0`, `abs(mass_drift) < 1e-9`.)

## Что осталось
- Ничего (в рамках B6).

