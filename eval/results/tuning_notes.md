# How the thresholds were picked (dev set only)

Everything here used the 40-ticket dev challenge set and the Bitext validation split.
The 120-ticket test set was not run until these were frozen.

First dev run (thresholds picked before looking at data: confidence 0.50, similarity 0.70):
accuracy 0.675, handoff recall 1.00, but 13 of 17 easy tickets were needlessly handed off.

What I changed and why:

1. **Similarity threshold 0.70 -> 0.55.** Easy real tickets scored 0.56-0.79 against the
   closest past Bitext ticket; out-of-scope ones scored 0.49-0.65. The two overlap a lot, so
   similarity can only catch the most unusual tickets. For reference, 99% of Bitext validation
   tickets score above 0.71, which shows how different hand-written tickets are from Bitext's style.
2. **Intent = 50/50 blend of the TF-IDF classifier and a vote of the 10 nearest past tickets.**
   On the 21 dev tickets with one intent, accuracy went from 17/21 to 19/21, and it stayed at
   19/21 for every k (5, 10, 20) and temperature (0.02, 0.05) I tried, so it isn't a lucky setting.
   On 1,000 Bitext validation tickets it changed nothing (99.8% both ways).
3. **The LLM's "out of scope" vote only counts when intent confidence is under 0.90.** By itself
   the 3B model called "What number do I call to reach customer support?" out of scope.
   Every real out-of-scope dev ticket had intent confidence of 0.58 or lower.
4. **Gibberish rule.** "No clear request" used to mean fewer than 2 words found in the Bitext
   vocabulary, which flagged "The charger you sold me overheated and melted." Now it means
   fewer than 2 content words, or no known words at all (unless a risk keyword matched).
5. **Confidence threshold 0.50 -> 0.25.** The two wrong intent guesses on dev had confidence
   0.67 and 0.50, while three right ones were at 0.34-0.48. So confidence wasn't separating
   right from wrong here. The dev score is flat from 0.20 to 0.30, and I took the middle.

After tuning, dev scores 40/40. That number is tuned, so it means little. The test set
results are the ones to trust.
