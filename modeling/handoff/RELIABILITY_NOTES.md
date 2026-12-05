# Reliability limitation from the frozen 2026 test

The frozen model improves aggregate Berkeley Brier score relative to the empirical delay baseline, but it is not calibrated uniformly across local probability bands.

For Berkeley, 30-minute airport allowance, 3-minute transfer buffer, and allowable delay between -30 and 120 minutes:

- Predicted catch 85%-90%: mean prediction about 87.61%, observed catch about 79.20% in the 2026 test (2,101 flights).
- Predicted catch 95%-99%: mean prediction about 96.00%, observed catch about 94.27% (1,484 flights).

Do not advertise a hard 90% or 95% success guarantee. Show probabilities as conditional model estimates under scheduled-transit and fixed-airport-duration assumptions. These are groups, not individual guarantees; include sample-size/uncertainty context from the completion report.

No post-test recalibration or model replacement was performed. Any future correction is a new development version and requires a new honestly described evaluation; the 2026 holdout for this version has been consumed.
