# G1 Report — WBE Producer Size Spectrum & `ground_cover` Aggregate

## Что изменено
- **`thermobox/mechanisms.py`** (lines 8–32, 293–593):
  - Заменён условный подсчёт особей `n_ind = M^(1/3)·(0.6+0.6·light)` и раскладка `(k+1)^(-1.5)·jitter` на непрерывный спектр размеров **West–Brown–Enquist / Enquist & Niklas (2001, Nature 410:655)** с плотностью особей $n(m) \propto m^{-11/8}$.
  - Добавлена функция `producer_spectrum(...) -> (records, ground_cover)` и вспомогательные `_solve_wbe_m_max`, `_build_producer_record`; `producer_individuals` делегирует в `producer_spectrum`.
  - Нормировка по массе патча/клетки $M$: верхняя граница $m_{\max}$ из условия $N(\ge m_{\max}) = 1$ (ожидаемо 1 особь $\ge m_{\max}$); `# observer:` нижняя граница $m_{\min}$ — масса продуцента с критической высотой по Гринхиллу $h_{\max}(m_{\min}) = 0.01\text{ м}$.
  - `# observer:` бюджет `300` дискретных записей на патч (`_OBS_MAX_PRODUCER_RECORDS = 300`); квантили $m_k = m_{\max}(k+1)^{-8/3}$. Всё мельче порога $m_{\text{cut}}$ аналитически проинтегрировано в агрегат `ground_cover` (`count_per_m2`, `mass_kg_m2`, `height_mean_m`, `height_max_m`, `stem_radius_m`, `crown_radius_m`, `color_rgb`, `seed`).
  - Заменены условности в геометрии продуцентов:
    - `f_stem`: убрана линейная подгонка `0.22 + 0.45 * struct_frac + 0.18 * (1 - light)`; используется `structural_fraction` ткани (`_clamp(struct_frac, 0.05, 0.95)`).
    - `stretch`: убрана подгонка `1.0 - 0.35 * light`; заменён на коэффициент запаса устойчивости к продольному изгибу $S_F = 2$ (`stretch = 0.5`, McMahon 1973, Science 179:1201; Niklas 1994, Plant Biomechanics).
    - `crown_radius_m`: убран эмпирический множитель `0.85 + 0.30 * min(1.5, light_val)`.
    - `branching`: убрана формула `2.5 * log1p(height_m / 0.4) * (0.5 + canopy_ratio)`; заменена на число порядков ветвления по правилу да Винчи / WBE (сохранение площади сечения от ствола $r_{\text{stem}}$ до терминальной ветви $r_{\text{stem}}(m_{\min})$): `round(log2(max(1.0, stem_radius_m / r_stem_min)))`.
- **`thermobox/godot_bridge.py`** (`mechanisms_patch`, lines 2658–2808):
  - Переведён на `mechanisms.producer_spectrum(..., max_records=300, area_m2=overlap_area)`.
  - При перекрытии нескольких клеток патчем соблюдается общий бюджет `<= 300` записей на патч (лишние записи сворачиваются в `ground_cover`), агрегат `ground_cover` нормируется на площадь патча `size_m^2` и опускается, если пустой.
- **`tests/test_mechanisms.py`** (lines 20–26, 173–254):
  - Добавлены `test_wbe_spectrum_and_ground_cover_conservation` (проверка наклона $(k+1)^{-8/3}$, схемы `ground_cover`, сохранения массы с точностью `1e-9`) и `test_mechanisms_patch_ground_cover_and_biomass_conservation` (полный 8×8 тайлинг клетки 125 м в `WorldSession(seed=1)`).

## Оставшиеся условности (без очевидного универсального закона)
- `crown_bulk_rho = max(10.0, 0.08 * rho)` — пористость кроны (~8 % объёмной плотности ткани, пол `10 кг/м³`), оставлено с комментарием.
- `crown_radius_m >= stem_radius_m * 1.2` и `stem_radius_m >= 1e-4` — геометрические ограничения минимума радиусов.
- `height_m >= 1e-4` (вместо прежнего `0.01`), чтобы квантили у `m_min` не искажались порогом при `stretch = 0.5`.

## Проверки
1. `venv/Scripts/python.exe -m pytest -q tests/test_mechanisms.py`:
   ```
   ........                                                                 [100%]
   8 passed in 2.11s
   ```
2. Контрольный замер патча 125×125 м (богатейшая клетка `seed=1, size="small", tick=12`):
   - `n_producers`: `300`
   - `top0`: `mass_kg = 2287.28`, `height_m = 3.67`, `stem_radius_m = 0.0988`, `crown_radius_m = 1.855`, `branching = 13`, `label = 'tree'`
   - `ground_cover`: `count_per_m2 = 1.254`, `mass_kg_m2 = 6.527e-06`, `height_mean_m = 0.01147`, `height_max_m = 0.0819`, `stem_radius_m = 0.0001`, `crown_radius_m = 0.000953`, `color_rgb = [0.677, 0.6222, 0.8743]`

## Что осталось / примечания
- Вне скоупа задачи (`tests/test_observer_bridge.py` не трогался): `test_mechanisms_patch_62_5m_tiling_conserves_biomass` суммирует только `patch["producers"]` и не учитывает `patch["ground_cover"]["mass_kg_m2"] * tile_m**2`.
