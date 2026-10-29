# Formation starvation diagnosis (B3, diagnosis only)
## seed1_formation: alive_end=[False, False, False, False] deaths(first e<=0 tick)={0: 26, 1: 16, 2: 26, 3: 21} food=20 ox=10
- agent0: e0=? e_end=0.0 ticks_alive=25 eat_ticks=2 eat_net_sum=12.103 harv_put_sum=23.15 metab_sum=47.572 other_sum=45.003 acts=IDLE,HARV,CONS,CONS,CONS
- agent1: e0=? e_end=0.0 ticks_alive=15 eat_ticks=3 eat_net_sum=4.291 harv_put_sum=23.15 metab_sum=50.991 other_sum=26.471 acts=IDLE,CONS,CONS,CONS,CONS
- agent2: e0=? e_end=0.0 ticks_alive=25 eat_ticks=2 eat_net_sum=6.968 harv_put_sum=23.15 metab_sum=42.988 other_sum=43.161 acts=HARV,HARV,CONS,CONS,CONS
- agent3: e0=? e_end=0.0 ticks_alive=20 eat_ticks=2 eat_net_sum=15.211 harv_put_sum=23.15 metab_sum=40.605 other_sum=48.515 acts=IDLE,CONS,CONS,CONS,CONS
  - tick0 agent0 r=3 legacy_edible=[11, 20, 31, 32, 38, 44, 46, 52, 54, 55, 56, 59, 60, 61, 62, 63, 66, 67, 68, 69, 70, 71] formation_edible=[10, 11, 20, 31, 32, 38, 44, 46, 54, 55, 56, 60, 61, 62, 66, 67, 68, 69, 70, 71]
  - tick0 agent1 r=3 legacy_edible=[11, 20, 31, 32, 38, 42, 44, 46, 52, 55, 56, 57, 58, 59, 60, 61, 62, 63, 64, 65, 66, 67, 68, 69, 70, 71] formation_edible=[11, 20, 31, 32, 38, 42, 44, 46, 55, 56, 57, 58, 60, 61, 62, 64, 66, 67, 68, 69, 70, 71]
  - tick0 agent2 r=3 legacy_edible=[11, 20, 31, 32, 38, 42, 44, 46, 52, 54, 55, 56, 57, 58, 59, 60, 61, 62, 63, 64, 65, 66, 67, 68, 69, 70, 71] formation_edible=[10, 11, 20, 31, 32, 38, 42, 44, 46, 54, 55, 56, 57, 58, 60, 61, 62, 64, 66, 67, 68, 69, 70, 71]
  - tick0 agent3 r=3 legacy_edible=[11, 20, 31, 38, 42, 44, 46, 52, 55, 56, 57, 58, 59, 60, 61, 62, 63, 64, 65, 67, 68, 69, 70, 71] formation_edible=[11, 20, 31, 38, 42, 44, 46, 55, 56, 57, 58, 60, 61, 62, 64, 67, 68, 69, 70, 71]
## seed1_legacy: alive_end=[True, True, True, True] deaths(first e<=0 tick)={0: None, 1: None, 2: None, 3: None} food=21 ox=-1
- agent0: e0=? e_end=76.0921 ticks_alive=40 eat_ticks=3 eat_net_sum=43.483 harv_put_sum=24.295 metab_sum=47.658 other_sum=0.204 acts=IDLE,HARV,HARV,CONS,HARV
- agent1: e0=? e_end=53.5161 ticks_alive=40 eat_ticks=4 eat_net_sum=33.37 harv_put_sum=22.614 metab_sum=51.26 other_sum=0.115 acts=IDLE,CONS,HARV,EXPL,HARV
- agent2: e0=? e_end=59.7451 ticks_alive=40 eat_ticks=2 eat_net_sum=23.89 harv_put_sum=16.619 metab_sum=43.19 other_sum=0.136 acts=HARV,IMIT,CONS,HARV,HARV
- agent3: e0=? e_end=67.4637 ticks_alive=40 eat_ticks=2 eat_net_sum=34.459 harv_put_sum=25.397 metab_sum=40.783 other_sum=0.122 acts=IDLE,CONS,HARV,HARV,HARV
  - tick0 agent0 r=3 legacy_edible=[11, 21, 31, 32, 33, 34, 37, 39, 40, 41, 42, 43, 44, 47, 48, 49, 50, 51, 52, 53, 54, 55] formation_edible=[10]
  - tick0 agent1 r=3 legacy_edible=[11, 21, 31, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55] formation_edible=[]
  - tick0 agent2 r=3 legacy_edible=[11, 21, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55] formation_edible=[10]
  - tick0 agent3 r=3 legacy_edible=[11, 21, 31, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 49, 50, 51, 52, 53, 54, 55] formation_edible=[]
## seed3_formation: alive_end=[False, False, False, False] deaths(first e<=0 tick)={0: 28, 1: 27, 2: 22, 3: 22} food=21 ox=10
- agent0: e0=? e_end=0.0 ticks_alive=27 eat_ticks=4 eat_net_sum=14.546 harv_put_sum=29.606 metab_sum=42.343 other_sum=50.274 acts=IDLE,HARV,CONS,CONS,CONS
- agent1: e0=? e_end=0.0 ticks_alive=26 eat_ticks=3 eat_net_sum=5.312 harv_put_sum=17.479 metab_sum=44.57 other_sum=36.326 acts=IDLE,REST,CONS,HARV,CONS
- agent2: e0=? e_end=0.0 ticks_alive=21 eat_ticks=5 eat_net_sum=16.481 harv_put_sum=11.32 metab_sum=35.709 other_sum=52.601 acts=HARV,CONS,CONS,CONS,CONS
- agent3: e0=? e_end=0.0 ticks_alive=21 eat_ticks=3 eat_net_sum=6.622 harv_put_sum=22.472 metab_sum=42.985 other_sum=38.549 acts=IDLE,CONS,CONS,CONS,CONS
  - tick0 agent0 r=2 legacy_edible=[10, 17, 43, 48, 49, 56, 57, 61, 62] formation_edible=[17, 21, 43, 48, 49, 56, 57, 61, 62]
  - tick0 agent1 r=3 legacy_edible=[10, 17, 25, 43, 47, 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62, 63, 64] formation_edible=[17, 21, 25, 43, 47, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62, 63, 64]
  - tick0 agent2 r=2 legacy_edible=[10, 43, 48, 49, 50, 51, 52, 53, 54, 56, 57] formation_edible=[21, 43, 48, 49, 50, 52, 53, 54, 56, 57]
  - tick0 agent3 r=3 legacy_edible=[10, 17, 25, 43, 47, 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62, 63, 64] formation_edible=[17, 21, 25, 43, 47, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62, 63, 64]
## seed3_legacy: alive_end=[True, True, True, True] deaths(first e<=0 tick)={0: None, 1: None, 2: None, 3: None} food=13 ox=-1
- agent0: e0=? e_end=83.8901 ticks_alive=40 eat_ticks=3 eat_net_sum=51.44 harv_put_sum=16.443 metab_sum=42.339 other_sum=3.282 acts=IDLE,CONS,HARV,MOVE,HARV
- agent1: e0=? e_end=64.621 ticks_alive=40 eat_ticks=3 eat_net_sum=33.817 harv_put_sum=25.472 metab_sum=44.52 other_sum=0.261 acts=IDLE,CONS,HARV,MOVE,CONS
- agent2: e0=? e_end=74.882 ticks_alive=40 eat_ticks=2 eat_net_sum=39.086 harv_put_sum=8.0 metab_sum=35.797 other_sum=0.236 acts=HARV,IMIT,HARV,TELL,MOVE
- agent3: e0=? e_end=78.4489 ticks_alive=40 eat_ticks=3 eat_net_sum=46.815 harv_put_sum=28.714 metab_sum=42.969 other_sum=0.309 acts=IDLE,HARV,MOVE,CONS,HARV
  - tick0 agent0 r=2 legacy_edible=[10, 13, 17, 30, 31, 39, 40, 44, 45, 46] formation_edible=[]
  - tick0 agent1 r=3 legacy_edible=[10, 13, 17, 25, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48] formation_edible=[]
  - tick0 agent2 r=2 legacy_edible=[10, 13, 30, 31, 32, 33, 34, 35, 36, 39, 40, 44] formation_edible=[]
  - tick0 agent3 r=3 legacy_edible=[10, 13, 17, 25, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48] formation_edible=[]
## Where the energy goes (40-tick sums per agent)
- seed1 agent0: formation eat_net=12.1 metab=47.57 other=45.0 end_alive=False | legacy eat_net=43.48 metab=47.66 other=0.2 end_alive=True
- seed1 agent1: formation eat_net=4.29 metab=50.99 other=26.47 end_alive=False | legacy eat_net=33.37 metab=51.26 other=0.12 end_alive=True
- seed1 agent2: formation eat_net=6.97 metab=42.99 other=43.16 end_alive=False | legacy eat_net=23.89 metab=43.19 other=0.14 end_alive=True
- seed1 agent3: formation eat_net=15.21 metab=40.61 other=48.52 end_alive=False | legacy eat_net=34.46 metab=40.78 other=0.12 end_alive=True
- seed3 agent0: formation eat_net=14.55 metab=42.34 other=50.27 end_alive=False | legacy eat_net=51.44 metab=42.34 other=3.28 end_alive=True
- seed3 agent1: formation eat_net=5.31 metab=44.57 other=36.33 end_alive=False | legacy eat_net=33.82 metab=44.52 other=0.26 end_alive=True
- seed3 agent2: formation eat_net=16.48 metab=35.71 other=52.6 end_alive=False | legacy eat_net=39.09 metab=35.8 other=0.24 end_alive=True
- seed3 agent3: formation eat_net=6.62 metab=42.99 other=38.55 end_alive=False | legacy eat_net=46.81 metab=42.97 other=0.31 end_alive=True
## Mechanisms (HYPOTHESIS-labelled unless directly shown)
- M1 (shown by JSON tick0 tables): formation operational yield is zero for the reachable staple while legacy exergy is positive, so CONSUME returns without credit and paid activation is never spent/returned. Check tick0 legacy_edible vs formation_edible lists and eat_ticks/eat_net sums.
- M2 HYPOTHESIS: with no food income, the ~1.0/tick metabolism (+ gene/tox/surplus terms in metab column) grinds the 55-85 starting store to zero; first e<=0 ticks in deaths map mark the crossing.
- M3 HYPOTHESIS: harvest/decide loop never converts pool/waste lumps into edible inventory (harvest_put sums ~0 or inedible cids), so agents idle/move/rest while starving; compare harvest_put_sum vs inv_total and action strings.

## Lead note (2026-10-29, read from the JSON above)
- Strongest signal is NOT M1/M3: agents do eat in formation mode (eat_net 4-16 per agent vs 24-51 legacy) and do harvest (harv_put ~11-30, similar to legacy). The decisive term is `other`, an unexplained residual of the energy balance: 26-53 per agent over 40 ticks in formation vs 0.1-3.3 in legacy, i.e. about as large as metabolism. Some energy drain path active only in formation mode (with PoolLayer) is not tracked by this script. Follow-up B3b attributes it.
- M1 as written contradicts the numbers (food is eaten with positive net); M3 is contradicted by harv_put sums. Treat both as wrong; M2 is a restatement.
- The per-run `legacy_edible`/`formation_edible` lists are computed in different worlds (food/ox ids differ between modes), so comparing lists across modes is not meaningful.
