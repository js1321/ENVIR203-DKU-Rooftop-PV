# Rooftop solar potential at Duke Kunshan University

**ENVIR 203 · Fall 2026 · Kunshan, China**

How much electricity could 24 candidate roof sections generate? Under 2025 weather, the calibrated model estimates **3.404 GWh per year** from **3.29 MWp** of additional capacity. That is equivalent to **13.42%** of the 25.37 GWh the campus used in 2024. Actual avoided grid purchases depend on on-site demand. The study did not have hourly campus loads.

## Run offline

Use Python 3.9 or newer. The repository includes the input data and uses only the standard library.

```sh
git clone https://github.com/js1321/ENVIR203-DKU-Rooftop-PV.git
cd ENVIR203-DKU-Rooftop-PV
python model.py
python -m unittest -v
```

Open **`results/index.html`** in a browser. Use the slider to vary roof coverage and the selector to compare calibration methods. The page works offline. The root file `dashboard.html` is the template.

中文说明：下载并解压仓库，在项目目录运行 `python model.py`，再打开 `results/index.html`。可以调整屋顶覆盖率，对比逐月发电量、校准方法和不同天气条件下的结果。年发电量占比与实际购电减少比例有区别。

## Method and results

1. **Layout.** Reserve 30% of each roof for spacing and access. Divide each remaining area by 1.762 m × 1.134 m and round down per roof. The base case fits 7,152 modules rated at 460 W each, or 3,289.92 kWp. The area calculation does not establish structural suitability.
2. **Hourly physics.** Project irradiance onto a south-facing plane at 15°. Estimate module temperature from irradiance, air temperature and wind. Apply a power temperature coefficient of −0.29%/°C relative to 25°C. Model particle deposition and reset soiling at 1 mm of rain in an hour. For 2024, total precipitation serves as a proxy for rain. Other system losses and inverter efficiency leave a multiplier of 0.8417.
3. **Calibration.** Simulate the existing 35 kW array with 2024 conditions and compare monthly sums with the 12 readings in the university report (33,139 kWh total). The LAD fit minimizes the sum of absolute residuals through the origin. Its exact solution is the weighted median of observed-to-modeled ratios, with modeled monthly output as the weight.
4. **Validation and transfer.** Hold out each month and fit on the other eleven. Refit on all twelve months before projecting the proposed system under 2025 conditions. Results exclude generation from the existing array.

| Model | Full-year multiplier | 2024 monthly MAE on 35 kW array | 2025 proposed generation |
| --- | ---: | ---: | ---: |
| Uncalibrated | 1.000000 | 758.1 kWh | 4.412 GWh |
| Ordinary least squares | 0.794704 | 463.3 kWh | 3.506 GWh |
| Least absolute deviations (base case) | 0.771609 | 454.4 kWh | 3.404 GWh |

The fitted multiplier absorbs site-specific losses. Validation covers one array and one year. A future installation may have different shading, orientation and maintenance. Changing roof coverage to 60% or 80% gives 2.917 or 3.891 GWh with the same LAD factor. These are layout scenarios.

## Files

- [model.py](model.py) implements weather alignment, solar geometry, losses, calibration and sensitivity tests.
- [areas.csv](areas.csv) lists the project team's Google Earth plan-area measurements in m² for 24 roof sections, totaling 20,448.12 m².
- [weather.json](weather.json) contains the seven original API responses keyed by the labels in [sources.txt](sources.txt). January boundary observations align hourly averages and energy intervals to local time (Asia/Shanghai).
- Running the model refreshes seven CSVs in `results/`. Use `annual2025.csv`, `monthly2025.csv`, `daily2025.csv` and `hourly2025.csv` for time series, `roofs.csv` for individual areas, `validation2024.csv` for held-out predictions and `sensitivity.csv` for one-at-a-time scenarios. The primary energy column is `LAD_kWh`, or `LAD_fixed_kWh` in the sensitivity table.

## Data and attribution

- [DKU 2024 Sustainability Report](https://sustainability.dukekunshan.edu.cn/wp-content/uploads/2026/01/DKU-2024-Sustainability-Report_Final.pdf), pp. 59–62, Figure 27. The analysis assigns the monthly series to 2024 based on its report context.
- [Open-Meteo historical weather](https://open-meteo.com/en/docs/historical-weather-api) and [air quality](https://open-meteo.com/en/docs/air-quality-api), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Contains modified Copernicus Climate Change Service (ERA5/ECMWF) and Atmosphere Monitoring Service (CAMS Global) information for 2024–2025. The project aligns hourly series and scales fine and coarse particulate means to the [2024](https://www.ks.gov.cn/kss/jsxm/202505/c77867d460e5433dab297f3d0b42a9d7.shtml) and [2025](https://www.ks.gov.cn/kss/jsxm/202606/49ee9453e21e4f3ab48c6e7a30daa48b.shtml) Kunshan bulletins.
- [Trina Solar module specifications](https://vertexsplus.trinasolar.com/wp-content/uploads/2024/09/240831_Datasheet_Vertex-S_NEG9R.28_EN_2024_C_web.pdf) and [PVWatts loss assumptions](https://doi.org/10.2172/1158421). The dashboard links to the solar geometry, temperature and soiling methods.

