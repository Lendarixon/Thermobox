"""Pluggable AI / LLM Narrative & Quest Director for Thermobox.

Supports three backends with zero mandatory dependencies:
  - "offline": fast physics-grounded procedural lore + neural_curator beat selection
  - "api": OpenAI-compatible HTTP endpoint (Ollama, LM Studio, OpenAI, OpenRouter, etc.)
  - "gguf": local GGUF model via llama_cpp or llama-cli on PATH
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import shutil
import subprocess
from typing import Any
import urllib.error
import urllib.request

from . import neural_curator


@dataclass
class AIConfig:
    backend: str = "offline"  # offline | api | gguf
    api_url: str = "http://localhost:11434/v1"
    api_key: str = ""
    model: str = "llama3.2"
    gguf_path: str = ""
    lang: str = "en"
    timeout_s: float = 18.0


def _world_name_from_seed(seed: int, solvent: str) -> str:
    syllables_a = ("Aet", "Kor", "Vyr", "Sol", "Thal", "Nyr", "Oph", "Zeph", "Kael", "Drav")
    syllables_b = ("ion", "ara", "is", "os", "um", "en", "ath", "or", "ia", "ul")
    s = abs(int(seed))
    a = syllables_a[s % len(syllables_a)]
    b = syllables_b[(s // 7 + len(solvent)) % len(syllables_b)]
    return f"{a}{b}-{s % 97:02d}"


class AIDirector:
    """Generates world lore, dynamic quests, and chronicle chapters."""

    def __init__(self) -> None:
        self.config = AIConfig()
        self.last_error: str = ""

    def configure(self, cfg: dict[str, Any]) -> dict[str, Any]:
        backend = str(cfg.get("backend", cfg.get("ai_backend", self.config.backend))).strip().lower()
        if backend not in ("offline", "api", "gguf"):
            backend = "offline"
        self.config.backend = backend
        if "api_url" in cfg or "ai_api_url" in cfg:
            self.config.api_url = str(cfg.get("api_url", cfg.get("ai_api_url", self.config.api_url))).strip()
        if "api_key" in cfg or "ai_api_key" in cfg:
            self.config.api_key = str(cfg.get("api_key", cfg.get("ai_api_key", self.config.api_key))).strip()
        if "model" in cfg or "ai_model" in cfg:
            self.config.model = str(cfg.get("model", cfg.get("ai_model", self.config.model))).strip() or "llama3.2"
        if "gguf_path" in cfg or "ai_gguf_path" in cfg:
            self.config.gguf_path = str(cfg.get("gguf_path", cfg.get("ai_gguf_path", self.config.gguf_path))).strip()
        if "lang" in cfg:
            lang = str(cfg["lang"]).strip().lower()
            if lang in ("en", "ru"):
                self.config.lang = lang
        return {"configured": True, "backend": self.config.backend, "model": self.config.model}

    def _call_openai_api(self, system_prompt: str, user_prompt: str) -> str | None:
        url = self.config.api_url.rstrip("/")
        if not url:
            self.last_error = "empty api_url"
            return None
        if not url.endswith("/chat/completions"):
            url = f"{url}/chat/completions"
        payload = json.dumps({
            "model": self.config.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.7,
            "max_tokens": 320,
        }).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if self.config.api_key:
            headers["Authorization"] = f"Bearer {self.config.api_key}"
        req = urllib.request.Request(url, data=payload, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.config.timeout_s) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            choices = body.get("choices") or []
            if choices:
                return str(choices[0]["message"]["content"]).strip()
            self.last_error = "empty choices from API"
            return None
        except Exception as exc:
            self.last_error = f"{type(exc).__name__}: {exc}"
            return None

    def _call_gguf(self, system_prompt: str, user_prompt: str) -> str | None:
        path = self.config.gguf_path
        if not path:
            self.last_error = "empty gguf_path"
            return None
        prompt = f"{system_prompt}\n\n{user_prompt}\n\nJSON:"
        try:
            from llama_cpp import Llama  # type: ignore

            llm = Llama(model_path=path, n_ctx=1024, verbose=False)
            out = llm(prompt, max_tokens=280, temperature=0.7)
            txt = str(out["choices"][0]["text"]).strip()
            return txt
        except ImportError:
            pass
        except Exception as exc:
            self.last_error = f"llama_cpp error: {exc}"
            return None

        cli = shutil.which("llama-cli") or shutil.which("main")
        if cli:
            try:
                res = subprocess.run(
                    [cli, "-m", path, "-p", prompt, "-n", "240", "--temp", "0.7"],
                    capture_output=True,
                    text=True,
                    timeout=self.config.timeout_s,
                )
                if res.returncode == 0 and res.stdout.strip():
                    return res.stdout.strip()
            except Exception as exc:
                self.last_error = f"llama-cli error: {exc}"
                return None

        self.last_error = "GGUF runtime not installed (install llama-cpp-python or llama-cli)"
        return None

    def _try_llm_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any] | None:
        self.last_error = ""
        raw: str | None = None
        if self.config.backend == "api":
            raw = self._call_openai_api(system_prompt, user_prompt)
        elif self.config.backend == "gguf":
            raw = self._call_gguf(system_prompt, user_prompt)
        if not raw:
            return None
        start = raw.find("{")
        end = raw.rfind("}")
        if start >= 0 and end > start:
            try:
                parsed = json.loads(raw[start : end + 1])
                if isinstance(parsed, dict):
                    return parsed
            except json.JSONDecodeError:
                pass
        return {"summary": raw[:380]}

    def _offline_lore(
        self,
        world_meta: dict[str, Any],
        neural_score: dict[str, Any],
        beat_id: str,
        mode: str,
    ) -> dict[str, Any]:
        seed = int(world_meta.get("seed", 1))
        star_k = int(round(float(world_meta.get("star_T_eff_K", 5772.0))))
        mean_k = int(round(float(world_meta.get("mean_T_K", 285.0))))
        solvent = str(world_meta.get("solvent", "H2O"))
        life_el = str(world_meta.get("life_element", "C"))
        lim_el = str(world_meta.get("limiting_element", "")) or life_el
        planet_name = _world_name_from_seed(seed, solvent)
        ru = self.config.lang == "ru"

        beat_texts = {
            "famine_crisis": (
                "Эпоха Голода" if ru else "Era of Scarcity",
                f"Преодолеть дефицит {lim_el}" if ru else f"Overcome {lim_el} Bottleneck",
                (
                    f"Популяция на {planet_name} упёрлась в нехватку элемента {lim_el}. Внесите нутриенты или найдите богатую жилу."
                    if ru
                    else f"Organisms on {planet_name} are bottlenecked by {lim_el}. Seed nutrients or locate mineral-rich ground."
                ),
            ),
            "market_awakening": (
                "Пробуждение Рынка" if ru else "Market Awakening",
                "Расцвет бартерных путей" if ru else "Expand Barter Networks",
                (
                    f"Агенты освоили обмен соединениями на базе {life_el}. Поддержите торговые узлы биомассой."
                    if ru
                    else f"Agents are actively bartering {life_el}-based compounds. Sustain trade hubs with fresh biomass."
                ),
            ),
            "lineage_ascension": (
                "Восхождение Поколений" if ru else "Lineage Ascension",
                "Эволюционный скачок" if ru else "Guide Evolutionary Leap",
                (
                    f"Новые поколения адаптируются к среде {planet_name} ({mean_k} K, {solvent}). Сохраните разнообразие видов."
                    if ru
                    else f"New generations are adapting to {planet_name} ({mean_k} K, {solvent}). Preserve genetic diversity."
                ),
            ),
            "thermal_shift": (
                "Термальный Сдвиг" if ru else "Thermal Shift",
                "Стабилизировать климат" if ru else "Stabilize Thermal Balance",
                (
                    f"Звезда ({star_k} K) меняет тепловой режим поверхности. Используйте тепловой импульс или соберите отходы."
                    if ru
                    else f"The {star_k} K star drives sharp thermal gradients. Balance heat or reclaim excess waste."
                ),
            ),
            "biosphere_bloom": (
                "Цветение Биосферы" if ru else "Biosphere Bloom",
                "Удержать равновесие" if ru else "Sustain Planetary Equilibrium",
                (
                    f"Биосфера {planet_name} процветает (оценка нейросети: {neural_score.get('overall', 0)}/100). Удерживайте баланс 30 часов."
                    if ru
                    else f"{planet_name}'s biosphere is thriving (Neural Score {neural_score.get('overall', 0)}/100). Hold equilibrium for 30 hours."
                ),
            ),
            "catalyst_hunt": (
                "Охота за Катализатором" if ru else "Catalyst Hunt",
                f"Синтез и поиск {lim_el}" if ru else f"Synthesize & Harvest {lim_el}",
                (
                    f"Химия мира требует редких реагентов ({lim_el}) для прорыва в сложности соединений."
                    if ru
                    else f"World chemistry demands scarce {lim_el} catalysts to unlock higher-order reactions."
                ),
            ),
        }
        era_name, quest_title, quest_desc = beat_texts.get(beat_id, beat_texts["biosphere_bloom"])
        if ru:
            role_txt = "Вы — Хранитель биосферы." if mode != "rpg" else "Вы — живой организм в этом мире."
            summary = (
                f"Планета {planet_name} вращается вокруг звезды {star_k} K (средняя T={mean_k} K, "
                f"растворитель {solvent}, основа жизни {life_el}). Оценка Decide-модели: "
                f"{neural_score.get('overall', 0)}/100 ({neural_score.get('verdict', 'viable')}). {role_txt}"
            )
        else:
            role_txt = "You are the planetary Steward." if mode != "rpg" else "You walk this world as a living organism."
            summary = (
                f"Planet {planet_name} orbits a {star_k} K star (mean {mean_k} K, solvent {solvent}, "
                f"life basis {life_el}). Decide-Model score: {neural_score.get('overall', 0)}/100 "
                f"({neural_score.get('verdict', 'viable')}). {role_txt}"
            )
        return {
            "planet_name": planet_name,
            "era_name": era_name,
            "summary": summary,
            "quest_title": quest_title,
            "quest_desc": quest_desc,
            "beat_id": beat_id,
            "source": "offline",
            "neural_score": neural_score,
            "error": self.last_error,
        }

    def generate_genesis_lore(
        self,
        world_meta: dict[str, Any],
        neural_score: dict[str, Any],
        mode: str = "steward",
    ) -> dict[str, Any]:
        beat_id = "biosphere_bloom" if float(neural_score.get("overall", 50.0)) >= 70.0 else "catalyst_hunt"
        base = self._offline_lore(world_meta, neural_score, beat_id, mode)
        if self.config.backend == "offline":
            return base
        lang_label = "Russian" if self.config.lang == "ru" else "English"
        sys_p = (
            f"You are the Narrative Director for Thermobox, a physics-based chemistry & economy simulation. "
            f"Respond ONLY with valid JSON containing keys: planet_name, era_name, summary, quest_title, quest_desc. "
            f"Write in {lang_label}. Keep summary under 45 words and quest_desc under 30 words."
        )
        usr_p = f"World physics: {json.dumps(world_meta)} | Neural score: {json.dumps(neural_score)} | Mode: {mode}"
        llm_res = self._try_llm_json(sys_p, usr_p)
        if llm_res:
            for k in ("planet_name", "era_name", "summary", "quest_title", "quest_desc"):
                if llm_res.get(k):
                    base[k] = str(llm_res[k])
            base["source"] = self.config.backend
        base["error"] = self.last_error
        return base

    def generate_chapter(
        self,
        world_meta: dict[str, Any],
        neural_score: dict[str, Any],
        telemetry: dict[str, Any],
        recent_events: list[dict[str, Any]],
        mode: str = "steward",
    ) -> dict[str, Any]:
        beat = neural_curator.select_narrative_beat(telemetry)
        beat_id = str(beat["beat_id"])
        base = self._offline_lore(world_meta, neural_score, beat_id, mode)
        base["beat_confidence"] = beat["confidence"]
        if self.config.backend == "offline":
            return base
        lang_label = "Russian" if self.config.lang == "ru" else "English"
        sys_p = (
            f"You are the Narrative Director for Thermobox. Respond ONLY with valid JSON keys: "
            f"era_name, summary, quest_title, quest_desc. Write in {lang_label}."
        )
        usr_p = (
            f"Beat: {beat_id} | Telemetry: {json.dumps(telemetry)} | "
            f"Recent events: {json.dumps(recent_events[-5:])}"
        )
        llm_res = self._try_llm_json(sys_p, usr_p)
        if llm_res:
            for k in ("era_name", "summary", "quest_title", "quest_desc"):
                if llm_res.get(k):
                    base[k] = str(llm_res[k])
            base["source"] = self.config.backend
        base["error"] = self.last_error
        return base
