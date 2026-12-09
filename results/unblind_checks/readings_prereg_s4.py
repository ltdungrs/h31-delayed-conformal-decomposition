# Applies PREREG_O1 v1.1 section 4 pre-stated readings to analysis_O1.json (no other analysis).
import json, sys
a = json.load(open(sys.argv[1], encoding="utf-8"))
C = {(c["dataset"], c["name"]): c for c in a["contrasts"]}
ds = sorted({c["dataset"] for c in a["contrasts"]})
sig = lambda c: c["p_holm"] < 0.05
print("R-L1 (L1_bc_at_fixed, p_holm<0.05, sign):")
for d in ds:
    c = C[(d, "L1_bc_at_fixed")]
    print(f"  {d}: matters={sig(c)} direction={'BC better' if c['D']>0 else 'BC worse'} D={c['D']:+.4f} p_holm={c['p_holm']:.4f}")
n = sum(1 for d in ds if sig(C[(d,"L2_grhat_vs_gdelay")]) and C[(d,"L2_grhat_vs_gdelay")]["D"] > 0)
print(f"R-L2 datasets with grhat>gdelay significant: {n}/3 -> matters={n>=2}")
n = sum(1 for d in ds if sig(C[(d,"INT_grhat_on_bc")]) and C[(d,"INT_grhat_on_bc")]["D"] > 0)
print(f"R-INT datasets with grhat on BC D>0 significant: {n}/3 -> adds={n>=2}")
ok = []
for d in ds:
    four = [C[(d,k)] for k in ("DELTA_vs_bc_faci","DELTA_vs_acmcp","DELTA_vs_kt","DELTA_vs_upocp")]
    allwin = all(c["D"] > 0 and sig(c) for c in four)
    cv = a["coverage_valid"][d]["bc_aci_grhat"]
    print(f"  {d}: all4 DELTA D>0&sig={allwin} bc_aci_grhat coverage_valid={cv}  [" + ", ".join(f"{c['name'][9:]} D={c['D']:+.4f}" for c in four) + "]")
    ok.append(allwin and cv)
print(f"R-DELTA datasets passing: {sum(ok)}/3 -> {'SUPPORTED' if sum(ok)>=2 else 'NOT SUPPORTED'}")
