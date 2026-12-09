# Day 2 Accuracy & Model Evaluation Report

## 1. Price-List Photo Extraction (10 Photos — Tesseract v5.4.0 OCR)
- **Photos Tested:** 10
- **Total Line Items:** 40
- **Item Detection Recall:** 100.0%
- **Price Field Accuracy:** 97.5%

## 2. Supplier Bill Extraction (30 Documents — Tesseract v5.4.0 OCR)
- **Documents Tested:** 30
- **Supplier Accuracy:** 100.0%
- **Date Accuracy:** 100.0%
- **Grand Total Accuracy:** 100.0%
- **Math Validation Pass Rate:** 83.33%
- **Line-Item (Name + Qty) Accuracy:** 95.56%

## 3. Demand Forecasting (Seasonal Naive vs. HistGradientBoostingRegressor)
- **Seasonal Naive WAPE:** 1.9625
- **ML (with Eid & Sale Promo Features) WAPE:** 2.0362
- **Selected Model:** `seasonal_naive`

## 4. Recommendations (Precision@5 vs. Popularity Baseline)
- **Held-Out Baskets Evaluated:** 61
- **Popularity Baseline Precision@5:** 0.0098
- **Personalized Co-Purchase Precision@5:** 0.0098
