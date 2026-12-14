"""DKU rooftop PV screening. Python 3.9+, standard library. Run offline: python model.py"""

import csv
import datetime as dt
import json
import math as m
import statistics as st
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "results"


def read_areas():
    with (ROOT / "areas.csv").open(encoding="utf8", newline="") as src:
        return [float(row["area_m2"]) for row in csv.DictReader(src)]


areas = read_areas()
# DKU Sustainability Report, ch. 2 pp. 59–61, Fig. 27. 12 monthly kWh and annual campus kWh.
obs = [1670, 1515, 2825, 2630, 3820, 2571, 4133, 4391, 3435, 2392, 2098, 1659]
demand = 25370111
assert sum(obs) == 33139 and len(areas) == 24 and round(sum(areas), 2) == 20448.12


def count(f):
    return [int(x * f / (1.762 * 1.134)) for x in areas]


N = count(0.70)
kw = sum(N) * 0.46
# PVWatts default loss categories, excluding soiling (computed by HSU); fixed inverter efficiency.
other = m.prod(1 - x / 100 for x in (3, 2, 2, 0.5, 1.5, 1, 3)) * 0.96


def inputs(year, weather):
    def load(name):
        return weather[name]["hourly"]

    tag = "24" if year == 2024 else ""
    w = load("met" + tag)
    p = load("pm" + tag)
    end = load("jan" + str(year + 1))
    n = 8784 if tag else 8760
    assert w["time"] == p["time"] and len(w["time"]) == n
    assert all(
        len(v) == n and None not in v for series in [w, p] for v in series.values()
    )
    fine = p["pm2_5"]
    coarse = [max(0, b - a) for a, b in zip(fine, p["pm10"])]
    mf, mc = (29, 18) if tag else (28, 21)
    sf = mf / st.mean(fine)
    sc = mc / st.mean(coarse)
    rain = load("rain25") if not tag else None
    if rain:
        assert rain["time"][:n] == w["time"] and rain["time"][n] == end["time"][0]
    for i, t in enumerate(w["time"]):
        time = dt.datetime(year, 1, 1) + dt.timedelta(hours=i)
        assert time.isoformat(timespec="minutes") == t

        def last(k, i=i):
            return w[k][i + 1] if i + 1 < n else end[k][0]

        def avg(k, i=i, last=last):
            return (w[k][i] + last(k)) / 2

        # Energy, rainfall: hour ending at t+1; PM: hour-start sample. Time stamp is start, UTC+8.
        yield (
            t,
            time.timetuple().tm_yday,
            time.hour + 0.5,
            avg("temperature_2m"),
            avg("wind_speed_10m"),
            avg("cloud_cover"),
            last("precipitation"),
            rain["rain"][i + 1] if rain else last("precipitation"),
            last("shortwave_radiation"),
            last("diffuse_radiation"),
            last("direct_normal_irradiance"),
            fine[i],
            p["pm10"][i],
            fine[i] * sf,
            coarse[i] * sc,
        )


def run(data, tilt=15, threshold=1, pm=1, mode="adjusted"):
    b = m.radians(tilt)
    lat = m.radians(31.418)
    dust = 0
    for t, d, h, temp, wind, cloud, prec, rain, g, dh, dn, raw25, raw10, f, c in data:
        # NOAA fractional year, solar time and declination; south-facing fixed plane.
        a = 2 * m.pi / (366 if t.startswith("2024") else 365) * (d - 1 + (h - 12) / 24)
        eq = 229.18 * (
            0.000075
            + 0.001868 * m.cos(a)
            - 0.032077 * m.sin(a)
            - 0.014615 * m.cos(2 * a)
            - 0.040849 * m.sin(2 * a)
        )
        dec = (
            0.006918
            - 0.399912 * m.cos(a)
            + 0.070257 * m.sin(a)
            - 0.006758 * m.cos(2 * a)
            + 0.000907 * m.sin(2 * a)
            - 0.002697 * m.cos(3 * a)
            + 0.00148 * m.sin(3 * a)
        )
        ha = m.radians(15 * (h - 12) + 0.894 + eq / 4)

        def proj(x, dec=dec, ha=ha):
            return m.sin(x) * m.sin(dec) + m.cos(x) * m.cos(dec) * m.cos(ha)

        z = proj(lat)
        ci = proj(lat - b)
        # Isotropic sky and albedo 0.20. Preserve GHI at tilt 0 and in partial sunrise bins.
        beam = max(0, g - dh)
        direct = beam * max(0, ci) / z if z > 0.065 else max(0, beam + dn * (ci - z))
        poa = (
            max(0, direct + dh * (1 + m.cos(b)) / 2 + 0.2 * g * (1 - m.cos(b)) / 2)
            if g > 0
            else 0
        )
        # Faiman module temperature with 10 m wind as a proxy.
        tm = temp + poa / (25 + 6.84 * wind)
        ft = 1 - 0.0029 * (tm - 25)
        if mode == "raw":
            f, c = raw25, max(0, raw10 - raw25)
        if mode == "coarse":
            f = 0
        # HSU particle deposition. Reset accumulated dust on a cleaning rain.
        dust += (0.0009 * f + 0.004 * c) * 0.0036 * m.cos(b) * pm
        if rain >= threshold:
            dust = 0
        sr = 1 - 0.3437 * m.erf(0.17 * dust**0.8473)
        ref = poa / 1000 * other
        yield {
            "time": t,
            "Tair_C": temp,
            "wind10_ms": wind,
            "cloud_pct": cloud,
            "precip_mm": prec,
            "rain_proxy_mm": rain,
            "GHI_Wm2": g,
            "DHI_Wm2": dh,
            "DNI_Wm2": dn,
            "PM25_raw": raw25,
            "PM10_raw": raw10,
            "PM25_adj": f,
            "PM10_adj": f + c,
            "POA_Wm2": poa,
            "Tmod_C": tm,
            "temp_factor": ft,
            "soiling_factor": sr,
            "ref": ref,
            "clean": ref * ft,
            "yld": ref * ft * sr,
        }


def group(rows, n):
    out = defaultdict(list)
    for r in rows:
        out[r["time"][:n]].append(r)
    return out


def S(rr, k):
    return m.fsum(r[k] for r in rr)


def mean(rr, k):
    return S(rr, k) / len(rr)


def fit(x, y, lad=False):
    if not lad:
        return sum(a * b for a, b in zip(x, y)) / sum(a * a for a in x)
    # Non-negative one-coefficient LAD linear program, exact weighted median solution.
    cum = 0
    for ratio, w in sorted((b / a, a) for a, b in zip(x, y)):
        cum += w
        if cum >= sum(x) / 2:
            return ratio


def main():
    OUTPUT.mkdir(exist_ok=True)
    weather = json.loads((ROOT / "weather.json").read_text(encoding="utf8"))
    a24 = list(inputs(2024, weather))
    a25 = list(inputs(2025, weather))
    h24 = list(run(a24))
    h25 = list(run(a25))
    x = [35 * S(r, "yld") for r in group(h24, 7).values()]

    def loo(i, lad):
        return x[i] * fit(x[:i] + x[i + 1 :], obs[:i] + obs[i + 1 :], lad)

    k = fit(x, obs)
    kl = fit(x, obs, True)
    val = [
        {
            "month": f"2024-{i + 1:02d}",
            "DKU_kWh": y,
            "physics_kWh": x[i],
            "OLS_fit_kWh": k * x[i],
            "OLS_holdout_kWh": loo(i, False),
            "LAD_holdout_kWh": loo(i, True),
        }
        for i, y in enumerate(obs)
    ]

    def stats(key):
        e = [r[key] - r["DKU_kWh"] for r in val]
        return [
            st.mean(map(abs, e)),
            m.sqrt(st.mean(t * t for t in e)),
            sum(map(abs, e)) / sum(obs) * 100,
        ]

    def save(name, data):
        with open(
            OUTPUT / (name + ".csv"), "w", newline="", encoding="utf-8-sig"
        ) as fp:
            w = csv.DictWriter(fp, fieldnames=data[0].keys())
            w.writeheader()
            for r in data:
                w.writerow(
                    {a: round(b, 7) if type(b) == float else b for a, b in r.items()}
                )

    for r in h25:
        r["physical_kWh"] = r["yld"] * kw
        r["OLS_kWh"] = r["physical_kWh"] * k
        r["LAD_kWh"] = r["physical_kWh"] * kl

    def summary(date, rr):
        sun = [r for r in rr if r["GHI_Wm2"] > 0]
        return {
            "period": date,
            "Tair_C": mean(rr, "Tair_C"),
            "day_cloud_pct": mean(sun, "cloud_pct"),
            "rain_mm": S(rr, "rain_proxy_mm"),
            "PM25_ugm3": mean(rr, "PM25_adj"),
            "PM10_ugm3": mean(rr, "PM10_adj"),
            "GHI_kWh_m2": S(rr, "GHI_Wm2") / 1000,
            "POA_kWh_m2": S(rr, "POA_Wm2") / 1000,
            "Tmod_max_C": max(r["Tmod_C"] for r in rr),
            "temperature_loss_pct": 100 * (1 - S(rr, "clean") / S(rr, "ref")),
            "dust_loss_pct": 100 * (1 - S(rr, "yld") / S(rr, "clean")),
            "physical_kWh": S(rr, "physical_kWh"),
            "OLS_kWh": S(rr, "OLS_kWh"),
            "LAD_kWh": S(rr, "LAD_kWh"),
        }

    days = [summary(t, r) for t, r in group(h25, 10).items()]
    for r in days:
        r["sky"] = (
            "rain"
            if r["rain_mm"] >= 0.1
            else "mostly clear"
            if r["day_cloud_pct"] < 30
            else "mixed"
            if r["day_cloud_pct"] < 80
            else "overcast"
        )
    months = [summary(t, r) for t, r in group(h25, 7).items()]
    annual = summary("2025", h25)
    roofs = [
        {
            "id": i + 1,
            "area_m2": a,
            "modules": n,
            "capacity_kWp": n * 0.46,
            "module_area_m2": n * 1.762 * 1.134,
            "physical_kWh": n * 0.46 * S(h25, "yld"),
            "OLS_kWh": n * 0.46 * S(h25, "yld") * k,
        }
        for i, (a, n) in enumerate(zip(areas, N))
    ]
    cases = []
    for title, cov, args in [
        ("base", 0.7, {}),
        ("60% coverage", 0.6, {}),
        ("80% coverage", 0.8, {}),
        ("flat", 0.7, {"tilt": 0}),
        ("tilt 25", 0.7, {"tilt": 25}),
        ("clean rain 0.5 mm/h", 0.7, {"threshold": 0.5}),
        ("clean rain 3 mm/h", 0.7, {"threshold": 3}),
        ("raw CAMS", 0.7, {"mode": "raw"}),
        ("no PM2.5 deposition", 0.7, {"mode": "coarse"}),
        ("clean panels", 0.7, {"pm": 0}),
        ("no temperature effect", 0.7, {}),
    ]:
        rr = list(run(a25, **args))
        cap = sum(count(cov)) * 0.46
        yield1 = (
            S(rr, "yld")
            if title != "no temperature effect"
            else sum(r["ref"] * r["soiling_factor"] for r in rr)
        )
        cases.append(
            {
                "scenario": title,
                "kWp": cap,
                "physics_kWh": yield1 * cap,
                "OLS_fixed_kWh": yield1 * cap * k,
            }
        )
    for r in roofs:
        r["LAD_kWh"] = r["physical_kWh"] * kl
    for r in cases:
        r["LAD_fixed_kWh"] = r["physics_kWh"] * kl
    for r in val:
        r["LAD_fit_kWh"] = r["physics_kWh"] * kl
    assert (
        len(days) == 365
        and len(months) == 12
        and all(
            abs(S(rows, key) - annual[key]) < 0.001
            for rows in (days, months, roofs)
            for key in ["physical_kWh", "OLS_kWh", "LAD_kWh"]
        )
    )
    assert all(0 <= r["OLS_kWh"] <= kw and 0 <= r["soiling_factor"] <= 1 for r in h25)
    assert abs(annual["PM25_ugm3"] - 28) < 1e-5 and abs(annual["PM10_ugm3"] - 49) < 1e-5
    for name, rows in [
        ("hourly2025", h25),
        ("daily2025", days),
        ("monthly2025", months),
        ("roofs", roofs),
        ("validation2024", val),
        ("sensitivity", cases),
        ("annual2025", [annual]),
    ]:
        save(name, rows)

    data = [
        months,
        roofs,
        [
            {i: r[i] for i in ("sky", "LAD_kWh", "OLS_kWh", "physical_kWh")}
            for r in days
        ],
        cases,
        annual,
    ]
    page = (
        (ROOT / "dashboard.html")
        .read_text(encoding="utf8")
        .replace("DATA_HERE", json.dumps(data, ensure_ascii=False))
    )
    (OUTPUT / "index.html").write_text(page, encoding="utf8")
    print(
        f"{sum(N):,} modules | {kw:,.2f} kWp | LAD factor {kl:.6f} | OLS factor {k:.6f}"
    )
    print(
        f"2025 LAD generation: {annual['LAD_kWh']:,.0f} kWh ({annual['LAD_kWh'] / demand:.2%} of 2024 campus consumption)"
    )
    for field in ["physics_kWh", "OLS_holdout_kWh", "LAD_holdout_kWh"]:
        print(f"{field} monthly MAE: {stats(field)[0]:.1f} kWh")
    print("Open results/index.html for the interactive report.")


if __name__ == "__main__":
    main()
