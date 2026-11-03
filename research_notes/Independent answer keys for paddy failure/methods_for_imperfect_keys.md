# Statistical methods for evaluating a model when every answer key is imperfect (paddy failure, no ground truth)

Reading guide. Cited Findings are established results from the source named. Each carries a depth tag: **[full text]** means I read the paper text; **[abstract/snippet]** means I saw only an abstract, a repository summary or a search extract, so check before quoting. Inferences are my reasoning for this project and are not established in any source. Numbers marked "simulated" come from short scripts I ran with made-up inputs. They illustrate behaviour and are not project results. I did not touch project data. The project's radar base rate, plot-season counts and the pairing of 9%/17% with seasons are unknown to me, so every worked number below needs the real values substituted.

Notation used throughout: Y = true failure (latent), S = model score, R = radar-dip key, N = NDVI-anomaly key. π = P(Y), q = P(N+), r = P(R+), p = P(N+|R+). J = Se + Sp − 1 (Youden). m = PPV + NPV − 1 (markedness, the key's "informativeness").

## 1. Latent class analysis: Hui-Walter, Dawid-Skene, Bayesian latent class

### Takeaway
With two keys LCA is just-identified at best: it needs two populations, constant error rates and conditionally independent errors, and it fits the data perfectly whether or not those hold, so it gives no warning when they fail. In this setting the assumptions are doubtful and the outcome is rare, so LCA would mainly report the shared signal of the two keys, which may not be crop failure.

### Cited Findings
- **Hui-Walter assumptions.** Two tests on the same individuals in two populations with different prevalences, conditional independence of errors given true state, and error rates constant across populations; prevalences must be distinct. The authors say independence "should be reasonable if the tests have unrelated bases, e.g. X-ray versus blood test" — [Hui & Walter 1980, Biometrics 36:167](https://jhanley.biostat.mcgill.ca/bios601/CandH-ch0102/HuiWalter1980.pdf) [full text].
- **Counting rule.** Parameters do not exceed degrees of freedom when S ≥ R/(2^(R−1) − 1), for S populations and R tests. For R = 2, S = 2 the model is saturated: six parameters, six degrees of freedom — [Hui & Walter 1980](https://jhanley.biostat.mcgill.ca/bios601/CandH-ch0102/HuiWalter1980.pdf) [full text]. Modelling dependence needs at least three tests — [REVSTAT chapter](https://www.ine.pt/revstat/pdf/rs140105.pdf) [abstract/snippet].
- **Mirror solution.** Every solution has a twin (θ, α, β) to (1−θ, 1−β, 1−α), so a constraint such as Se + Sp > 1 must be imposed from prior knowledge. Without it the model cannot tell "failure" from "not failure" — [Hui & Walter 1980](https://jhanley.biostat.mcgill.ca/bios601/CandH-ch0102/HuiWalter1980.pdf) [full text].
- **Dependence cannot be fixed by more strata or tests when modelled conventionally.** Toft et al. argue that dropping conditional independence produces a lack of identifiability that adding tests or populations cannot solve in the way most studies model it — [Toft, Jørgensen & Højsgaard 2005, Prev Vet Med](https://www.sciencedirect.com/science/article/abs/pii/S0167587705000061) [abstract/snippet].
- **Estimators have no basis if independence fails.** With three tests under independence, closed-form estimates exist, but "the estimators clearly have no basis when it fails", and "careful justification of assumptions about the dependence between tests in diseased and nondiseased subjects is necessary" — [Pepe & Janes 2007, Biostatistics 8:474](https://pubmed.ncbi.nlm.nih.gov/17085745/) [abstract/snippet].
- **Misspecified dependence.** With few binary tests, accuracy estimates are biased under the wrong dependence structure and competing dependence models are hard to tell apart — [Albert & Dodd 2004, Biometrics 60:427](https://ideas.repec.org/a/bla/biomet/v60y2004i2p427-435.html) [abstract/snippet, via later summaries].
- **Rare outcomes.** With few positives from low prevalence, Hui-Walter estimates may be strongly influenced by priors or small-sample bias — [Hui-Walter surveillance extension, Sci Rep 2015](https://www.nature.com/articles/srep11861) [abstract/snippet]. I found no published prevalence threshold.
- **Priors.** Gustafson's argument, as cited in malaria work, is that moderate prior information can give reasonable inference from a non-identified model — [Bayesian LCM in malaria, PLoS ONE 2012](https://journals.plos.org/plosone/article?id=10.1371%2Fjournal.pone.0040633) [abstract/snippet]. That is a limited claim: the result inherits the priors.
- **Dawid-Skene.** EM estimates each rater's error rates when the true response is unobserved — [Dawid & Skene 1979, Applied Statistics 28:20](https://ideas.repec.org/a/bla/jorssc/v28y1979i1p20-28.html) [abstract/snippet]. The likelihood is nonconvex, so EM solution quality is hard to characterise — [Ibrahim et al., pairwise co-occurrences paper](https://arxiv.org/pdf/1909.12325) [abstract/snippet].

### Inferences
**What each variant needs and outputs for this project:**

| Method | Keys and populations | df vs parameters | Output | Verdict here |
|---|---|---|---|---|
| Hui-Walter | 2 keys, 2 populations | 6 vs 6, no test of fit | Se, Sp per key; π per population | Runs, but assumptions untestable and doubtful |
| Single-population 2 keys | 2 keys | 3 vs 5 | Nothing | Not identified |
| 3 keys, 1 population | 3 independent per-plot keys | 7 vs 7, no test of fit | Se, Sp, π | No third independent key exists yet |
| 4 keys or 3 keys, 2 populations | 4 or 3 | 15 vs 9; 14 vs 8 | As above, with some capacity for dependence | Data does not exist |
| Dawid-Skene | Same counting; it is an unrestricted LCA | Same | Per-key confusion matrix, per-plot posterior | Adds nothing over Hui-Walter with two keys |
| Bayesian LCA | 2 keys plus informative priors | Priors fill the gap | Posterior for Se, Sp, π | Priors would be guesses, no field data to set them |

- **Could the assumptions hold? Probably not.**
  - Independence: radar and optical have different physics, the closest thing to "unrelated bases". But both react to the same non-failure events: late transplanting, crop-calendar shifts, fallow or converted plots, harvest timing. These produce correlated false positives.
  - Constant error rates: natural populations (seasons, districts) differ in cloud, plot size and calendar, and those are exactly the things that move NDVI-key accuracy. Splitting by flood exposure gives good prevalence contrast but flooding alters radar directly, so Se/Sp change between groups.
  - Common target: the latent class is defined only by what the keys share. It might be "unusual season timing" rather than "failed crop". Nothing in the model names it.
- **Dependence has a large, invisible effect when the outcome is rare (simulated, large n, truth π = 3%/8%, radar Se/Sp 0.50/0.92, NDVI Se/Sp 0.30/0.985).** The fit stays exact in all rows, so no diagnostic warns.

| Added error covariance | Est. π1 / π2 (truth 0.03 / 0.08) | Est. radar Se (0.50) | Est. NDVI Se (0.30) |
|---|---|---|---|
| None | 0.030 / 0.080 | 0.50 | 0.30 |
| 0.05 among true failures | 0.021 / 0.056 | 0.68 | 0.42 |
| 0.005 among non-failures | 0.069 / 0.117 | 0.50 | 0.30 |

  The third row is the key one: a covariance of 0.005 among non-failures (both keys wrongly firing on about 0.6% of plots, against 0.12% if independent), which a calendar shift could plausibly produce, more than doubles the apparent failure rate in the low-prevalence population.
- **Precision is poor at rare rates (simulated, independence true, 3% vs 8%, 95% range of ML estimates).** At an effective n of 2,000 per population radar Se ranges 0.28–1.00; at 10,000, 0.37–0.72; at 50,000, 0.43–0.56. If the two populations are 5% vs 6%, even n = 10,000 gives radar Se 0.29–1.00 and NDVI Se 0.09–1.00. Effective n is plots divided by the design effect, and strong spatial clustering makes that design effect large.
- **The model is not a valid third key.** It was trained on the radar key, so S and R errors are dependent by construction. Other sensors giving NDVI (Landsat, MODIS) share the optical construct and the cloud problem. A thermal or evapotranspiration signal would be more independent per plot, but nothing has been shown yet about its error independence here.

### Gaps
- No source found that gives a minimum prevalence or sample size for Hui-Walter.
- Not fetched this session, cited from memory, verify before use: Walter & Irwig 1988 (J Clin Epidemiol 41:923, review of misclassified-data methods); Vacek 1985 (Biometrics 41:959, positive dependence inflates estimated accuracy, in line with the simulation above); Torrance-Rynard & Walter 1997 (Stat Med 16:2157); Joseph, Gyorkos & Coupal 1995 (Am J Epidemiol 141:263, Bayesian LCA); Dendukuri & Joseph 2001 (Biometrics 57:158, Bayesian dependence models); Goodman 1974 (Biometrika 61:215) and Allman, Matias & Rhodes 2009 (Ann Stat 37:3099) on identifiability.
- Search could not confirm the three-indicator identifiability result directly from Goodman. The counting above comes from Hui-Walter's own rule.

## 2. Triple collocation and categorical triple collocation

### Takeaway
Classical triple collocation is invalid for binary keys. Categorical triple collocation (CTC) accepts binary data but still needs three conditionally independent systems, and it gives only a ranking by balanced accuracy, not accuracy values. For two keys and a rare event it does not apply; the model cannot serve as the third system.

### Cited Findings
- **Classical TC** estimates signal and random-error variances from three collocated datasets with mutually uncorrelated errors — [Gruber PhD thesis, TU Wien 2016](https://repositum.tuwien.at/handle/20.500.12708/2438) [abstract/snippet]. Usual simplifying assumptions are an affine error model, zero-mean errors, error uncorrelated with signal, and mutually independent errors across datasets — [Frontiers in Remote Sensing 2024 review](https://www.frontiersin.org/journals/remote-sensing/articles/10.3389/frsen.2024.1395442/pdf) [abstract/snippet].
- **Violations matter even in its home domain.** At four soil-moisture watershed sites, non-orthogonal and error cross-covariance terms were a significant fraction of variance, and TC generally underestimated true random error — [Yilmaz & Crow 2014](https://open.metu.edu.tr/handle/11511/46717) [abstract/snippet].
- **Binary data breaks classical TC.** Binary variables are "strongly bounded, inducing correlations between the error and truth" — [CTC code README](https://github.com/kaighin/CTC) [full text]. Original method: [McColl et al. 2016, Remote Sensing of Environment 176:31](https://www.sciencedirect.com/science/article/abs/pii/S0034425716300104) [abstract/snippet; full text inaccessible].
- **What CTC assumes and outputs.** Errors are conditionally independent given truth. It "provides relative performance rankings of the three measurement systems" by balanced accuracy but "is not able to provide absolute estimates" — [Lyu et al. 2018, Remote Sensing of Environment 205:329](https://par.nsf.gov/servlets/purl/10085138) [full text]. Lyu et al. bootstrap (1,000 replicates) to get sampling error on rankings [same source].
- **Known failure modes.** Complex-valued estimates arise from too small a sample, from one system of very low accuracy, or from a violated assumption — [CTC README](https://github.com/kaighin/CTC) [full text]. No minimum sample size is given.
- **A related method gives absolute accuracies.** TCCA estimates confusion matrices from three classifiers, assuming conditional independence — [Pierdicca et al., earthquake damage](https://www.earth-prints.org/bitstream/2122/12123/4/TripleCollClassification2-5Settembre2016_v3.pdf) [full text]. Correlated errors are left "for future studies", noting latent class work found satisfying the model assumption "critical" [same source].
- **Rare-event behaviour of TCCA.** In simulation with classifiers far better than the NDVI key (false alarm 8–20%, misdetection 12–40%), 400,000 samples and at least 1,000 minority points, estimates of producer's and user's accuracy showed large deviations once prevalence fell below 0.01. The authors then skipped classes under 1% prevalence — [Chen et al. 2023, Remote Sensing 15:2255](https://ira.lib.polyu.edu.hk/bitstream/10397/105395/1/remotesensing-15-02255.pdf) [full text]. They also warn the estimate "could be invalid if the accuracy of the original data is too low", because errors then become correlated [same source].

### Inferences
- **Requirements against this project.** Three per-plot systems with independent errors: not available. Reasonable accuracy for each: doubtful for the NDVI key. Rare positives: 1–6% is above Chen's 1% danger line in part of the range, but their result relied on much stronger classifiers and a sample size this project is unlikely to have after clustering.
- **Balanced accuracy is a poor summary at low PPV.** A key can rank well on balanced accuracy while most of its positives are false. Since the AUC correction in Section 4 depends on PPV + NPV, a CTC ranking would not supply the number needed.
- **Pierdicca and Chen illustrate one route to "independence"**: build separate classifiers from different features or neighbourhoods. Chen generates two extra classifiers and tests independence on data with known truth. This project has no such labelled set to test independence on, so copying it would assert the assumption rather than support it.
- **Use the idea, not the method.** The useful part of TC here is the triad logic in Section 4: under conditional independence, cross-key association constrains each key's quality.

### Gaps
- The 2022 Remote Sensing of Environment paper on [CTC reliability for freeze/thaw](https://www.sciencedirect.com/science/article/abs/pii/S0034425722003467) returned HTTP 403; its findings are unread. It is the most directly relevant evaluation of CTC, so it is worth opening via library access.
- No source found on CTC specifically under class imbalance or for rare events. Chen's result is for TCCA, a related method.
- From memory, verify: Stoffelen 1998 (JGR 103:7755, original TC); McColl et al. 2014 (GRL 41:6229, extended TC); Gruber et al. 2016 (Int J Appl Earth Obs 45:200, review).

## 3. Weak supervision: Snorkel and confident learning

### Takeaway
These are training tools. Neither gives an honest evaluation with no clean labels: Snorkel's own results are scored on a hand-labelled test set, and confident learning's flagged errors were confirmed by humans. Using cleanlab to "fix" the test key using the model being tested is circular and would invalidate the result.

### Cited Findings
- **Data programming.** Labeling functions that are noisy and may conflict are modelled generatively to denoise a training set; the authors prove parameter recovery "in a handful of settings" — [Ratner et al. 2016, NeurIPS](https://arxiv.org/abs/1605.07723) [abstract].
- **Snorkel evaluation protocol.** It uses a small labelled development set for tuning, and "Final scores are reported on a held-out labeled test set" — [Ratner et al. 2017, PVLDB 11(3)](https://www.cl.cam.ac.uk/~ey204/teaching/ACS/R244_2018_2019/papers/Ratner_VLDB_2017.pdf) [full text].
- **Confident learning.** It assumes a class-conditional noise process and estimates the joint distribution of noisy and true labels — [Northcutt, Jiang & Chuang 2021, JAIR](https://arxiv.org/abs/1911.00068) [abstract]. Note it appeared in JAIR rather than JMLR.
- **Out-of-sample requirement.** "You should never provide predictions on the same datapoints used to train the model" — [cleanlab documentation](https://docs.cleanlab.ai/stable/tutorials/pred_probs_cross_val.html) [full text].
- **Label errors in test sets.** Flagged candidates were "human-validated via crowdsourcing", and about 51% were confirmed. So the algorithm's flags were roughly half right even in that benchmark setting, and the claim rested on human checking — [Northcutt, Athalye & Mueller 2021](https://arxiv.org/abs/2103.14749) [abstract].

### Inferences
- **Snorkel with two keys** has the same identifiability problem as Section 1, since its label model is in the same family as Dawid-Skene. Adding extra rules drawn from the same radar series does not add independence.
- **Class-conditional noise is violated here.** NDVI-key error depends on the inputs and context (cloud, plot size, calendar), not only on true class.
- **Circularity, quantified (simulated, score with no skill, 3% base rate).** Dropping labels the score disagrees with raises AUC from 0.50 to 0.56 (10% of positives, 1% of negatives removed), 0.61 (20%, 2%), and 0.74 (40%, 5%). A useless model can reach the project's 0.73 this way.
- **Legitimate limited uses.**
  - Use cleanlab to rank plot-seasons for manual image inspection. A student can check perhaps 100 flagged plots in high-resolution imagery, and that human check is the evidence.
  - Compare models trained on each key: train on R and test on N, and train on N and test on R. That is a sound robustness test. Soft labels from a label model can be tried for training, but never scored against themselves.

### Gaps
- Snorkel's correlation-structure work (Bach et al. 2017, ICML) was not read this session. No source found applying Snorkel or cleanlab to crop yield or crop failure proxies.

## 4. Effect of label noise on measured AUC: formulas, bounds, what 0.52 means

### Takeaway
There is an exact formula: under non-differential noise, measured AUC − 0.5 = m × (true AUC − 0.5). So a measured 0.52 is compatible with a true AUC of 0.73 if the NDVI key's m is about 0.087, and it is equally compatible with no skill. No assumption-free upper bound exists. The strongest claim that survives unknown noise is comparative: the sign of a difference between two models is identifiable.

### Cited Findings
- **Exact relation.** Under mutually contaminated distributions, AUC_corr = (1 − α − β)·AUC + (α + β)/2 for any scorer, where α is the share of true negatives within observed positives and β is the share of true positives within observed negatives. So α = 1 − PPV and β = 1 − NPV — [Menon et al. 2015, ICML, Corollary 3](https://proceedings.mlr.press/v37/menon15.pdf) [full text]. Those are flip rates given the observed label, not Se and Sp.
- **Same result in biostatistics.** AUC = (AUC* + (PPV + NPV)/2 − 1) / (PPV + NPV − 1), and ΔAUC = ΔAUC* / (PPV + NPV − 1), under independence of reference and biomarker given true state, with PPV + NPV > 1 — [Sun, Tang, Xie & Zhou 2024, Biometrics 80(3):ujae063](https://academic.oup.com/biometrics/article/80/3/ujae063/7712597) [read via reader tool].
- **Identifiability.** With accuracy unknown the AUC is not identified, but "the sign of the difference between two AUCs is identifiable" [same source]. Under weak positive dependence (ρ of 0.05–0.2) the ΔAUC bias is less sensitive because both AUCs shift the same way [same source].
- **Direction of bias.** With independence, the apparent AUC underestimates (bias about 0.13 at Se = Sp = 0.75, N = 1000); with large ρ it can overestimate [same source]. Bias depends on the covariance between test and imperfect reference — [comparison of correction methods, BMC Med Res Methodol 2021](https://bmcmedresmethodol.biomedcentral.com/articles/10.1186/s12874-021-01255-4) [abstract/snippet].
- **Staquet-type correction.** With known reference Se/Sp and conditional independence, the Staquet algebraic correction outperforms Brenner's [same BMC source; abstract/snippet].
- **Same pattern in land-cover work.** With 10% reference error, producer's accuracy was reported as underestimated by 18.5% with independent errors and overestimated by 12.3% with correlated errors — [Foody 2010, Remote Sensing of Environment](https://eprints.nottingham.ac.uk/2274/) [abstract/snippet; attribution from a search summary, confirm]. Reference error effects are greatest when change is rare [same source]. A binary example with over 90% reference accuracy overestimated class area by nearly six times — [Pengra et al. 2019, citing Foody 2013](https://www.fs.usda.gov/rm/pubs_journals/2019/rmrs_2019_pengra_b001.pdf) [abstract/snippet].

### Inferences
All derivations below follow from the two sources above; the formulas matched simulation to within about 0.002 in five parameter sets.

**(a) Rewriting m for rare keys.** m = J·π(1−π) / (q(1−q)). When the key's base rate is close to the true failure rate, m ≈ J. What matters is how often an NDVI-bad flag is right, which is why small differences in Sp have large effects when the event is rare.

**(b) What 0.52 is consistent with, assuming non-differential noise (S ⊥ N | Y).**

| If true AUC is | Required m for measured 0.52 | Roughly (q ≈ π ≈ 3%) |
|---|---|---|
| 0.55 | 0.40 | PPV ≈ 0.42 |
| 0.60 | 0.20 | PPV ≈ 0.22 |
| 0.65 | 0.133 | PPV ≈ 0.16 |
| 0.73 | 0.087 | PPV ≈ 0.11, about 9 in 10 NDVI flags wrong |
| 0.90 | 0.05 | PPV ≈ 0.08 |

The point estimate sets a floor (true AUC ≥ 0.52) only if the 0.52 is statistically above 0.5. Its confidence interval very likely includes 0.5 once clustering is handled. Under the null, the AUC standard error is about √(1/(12·n₊)) when negatives are plentiful. With 500 NDVI-bad plot-seasons and a design effect of 4 this gives a 95% half-width of about ±0.05. With 100 it gives about ±0.11. So 0.52 may carry little information either way.

**(c) Cross-key data can bound m from below, which caps true AUC.** If R ⊥ N | Y, then P(R+|N+) − P(R+|N−) = J_R × m_N, so m_N ≥ d′, where d′ is that observed difference. Hence true AUC ≤ 0.5 + (AUC_N − 0.5)/d′. The reverse conditional is P(R+|N+) = p·r/q. Because N is rare, this can be much larger than p, so "only 9–17% of radar-bad are NDVI-bad" may understate agreement.

Illustrative values (r is not known to me):

| p | q | r | P(R+\|N+) | d′ | AUC cap at measured 0.52 | Cap at 0.55 (e.g. CI top) | Path prediction, (d) |
|---|---|---|---|---|---|---|---|
| 0.09 | 0.03 | 0.10 | 0.30 | 0.21 | 0.60 | 0.74 | 0.55 |
| 0.09 | 0.06 | 0.10 | 0.15 | 0.05 | 0.88 | none | 0.51 |
| 0.17 | 0.03 | 0.10 | 0.57 | 0.48 | 0.54 | 0.60 | 0.61 |
| 0.17 | 0.06 | 0.20 | 0.57 | 0.39 | 0.55 | 0.63 | 0.59 |

Reading: if the keys share a common target with independent errors and d′ is sizeable, the model's true skill is capped well below 0.73. The cap is only as good as R ⊥ N | Y. Shared non-crop causes (calendar shifts, regional weather) inflate d′ and make the cap too tight. So compute d′ within district-season as well as pooled. Also note r ≤ q/p must hold, which is a quick consistency check on the project's reported rates.

**(d) Path check, needing only R and N and S on the same plot-seasons.** If S relates to N only through R, then AUC_N = 0.5 + d′·(AUC_R − 0.5) (the same identity, treating R as the class; matched simulation). Where this predicted value clearly exceeds 0.52, the model's radar skill is not on the part of the radar signal that NDVI confirms. Direct check: compute AUC(S, N) separately within R+ and within R−. This takes about an hour and may be the single most revealing number.

**(e) Differential noise: the radar 0.73 is not a lower bound.** R shares its source with S, so their errors correlate given Y. Simulated, with a key of Se 0.3, Sp 0.98, π 5%:

| Score–key error correlation given Y | Measured AUC if true AUC 0.73 | Measured AUC if true AUC 0.50 |
|---|---|---|
| 0 | 0.59 | 0.50 |
| 0.1 | 0.65 | 0.56 |
| 0.2 | 0.70 | 0.61 |
| 0.4 | 0.79 | 0.71 |

So a shared-source error correlation of about 0.4 can take a no-skill model to about the radar AUC. The 0.73 shows the model can reproduce the radar dip. It cannot by itself show skill on failure. Negative correlation is also possible (a clouded peak makes N fire exactly where S sees nothing unusual), which would mean 0.52 understates even more than the formula suggests.

**(f) Comparative claims are the most robust.** Under N's non-differential noise, "our model beats baseline B on the NDVI key" implies the same sign on true failure, whatever m is. Baselines to test: plot persistence (last season's status), district-season mean, rainfall-only. Effect sizes shrink by m, so power is low and this needs a cluster bootstrap. A non-significant result is uninformative, not proof of equality.

### Gaps
- Could not open the primary text of Staquet 1981 (J Chronic Dis 34:599), Begg 1987 (Stat Med 6:411), Henkelman, Kay & Bronskill 1990 (Med Decis Making 10:24, ROC without truth), or the chapters in Pepe 2003 and Zhou, Obuchowski & McClish 2011. These are cited from memory and should be checked before going in a report.
- [Emerson et al., "Biomarker validation with an imperfect reference: Issues and bounds", Stat Methods Med Res](https://science.oregonstate.edu/node/3276) is directly on the bounds question. I confirmed only that it exists via a faculty listing, not what it says. Worth obtaining.
- Bound (c) and check (d) are my derivations from the published identity. I did not find them published in this form, though I did not search exhaustively. Present them as derived.

## 5. Partial verification: missingness in the NDVI key that depends on cloud

### Takeaway
Begg-Greenes-type corrections assume missingness is explained by observed variables. Cloud likely breaks this, because clouds coincide with the heavy-rain and flood seasons that cause failure, and because partial cloud yields a wrong label as well as a missing one. Correction is feasible only as a sensitivity analysis with cheap diagnostics.

### Cited Findings
- **Begg & Greenes 1983** is a Bayes-theorem-based correction assuming disease status is missing at random given observed data — [Arifin & Yusof 2025 R tutorial](https://arxiv.org/pdf/2509.12217) [abstract/snippet]; see also [REVSTAT review](https://www.ine.pt/revstat/pdf/rs140104.pdf) [abstract/snippet].
- **Extension to continuous tests.** Alonzo & Pepe 2005 add continuous covariates, mean-score imputation, inverse probability weighting and semi-parametric efficient estimators that are doubly robust, under MAR — [Arifin & Yusof 2025](https://arxiv.org/pdf/2509.12217) [abstract/snippet].
- **AUC with residual selection.** Rotnitzky, Faraggi & Schisterman adjust for measured covariates and test results "and also for an assumed degree of residual selection bias", consistent if either the disease or the selection model is right — [JASA 2006, 101:1276](https://cris.haifa.ac.il/en/publications/doubly-robust-estimation-of-the-area-under-the-receiver-operating/) [abstract/snippet]. Extended to the whole ROC curve by [Fluss et al.](https://cris.haifa.ac.il/en/publications/estimation-of-the-roc-curve-under-verification-bias/) [abstract/snippet].
- **Nonignorable methods and software.** The R package [PVBcorrect](https://cran.uni-muenster.de/web/packages/PVBcorrect/refman/PVBcorrect.html) implements MAR and MNAR corrections for sensitivity, specificity, PPV and NPV, including Kosinski & Barnhart 2003 [abstract/snippet].
- **Cloud in crop seasons.** Early and mid-season have frequent cloud; some major agricultural areas fall below 70% clarity for more than half their 8-day composites — [Whitcraft et al. 2015, Remote Sensing of Environment](https://modis.gsfc.nasa.gov/sci_team/pubs/abstract.php?id=20047) [abstract]. In a subtropical rice region, usable cloud-free rate for Sentinel-2 was 47.7% — [Jiang et al. 2021, Remote Sensing](https://www.mdpi.com/2072-4292/13/15/2961) [abstract/snippet].

### Inferences
- **Mapping.** "Verified" = plot-season has enough clear Sentinel-2 views around peak to compute N. The index test is S. R is available for all plots, since radar sees through cloud, so it is a useful auxiliary variable.
- **Why MAR is doubtful.** Failure-causing storms bring cloud, so failed seasons may be the least verified. Whether MAR holds given S, R and rainfall is not testable from the data.
- **The bigger problem may be misclassification rather than missingness.** A label computed from a partly clouded series can miss the true peak and read as a low peak, producing a false NDVI-bad. Cloud then drives N's errors, and if cloud also affects S or R (rain alters backscatter), noise becomes differential. So verification-bias methods alone are not enough.
- **Feasible steps, about half a day:**
  1. Regress valid-label indicator on S, R, rainfall, district and season. If S does not predict validity given the others, naive AUC is less of a worry.
  2. Report AUC_N and N's base rate by clear-view-count tertile. If the base rate climbs as views fall, the key is reading cloud.
  3. Compute IPW AUC with P(valid | S, R, district, season, rainfall), with weights trimmed and a cluster bootstrap.
  4. Do a tipping-point analysis: impute missing N with failure odds multiplied by δ relative to observed plots, and report the δ at which conclusions change.
- **Limit on claims.** "Conclusions hold unless clouded plot-seasons have more than δ times the failure odds" is defensible. "Bias corrected" is not.

### Gaps
- Begg & Greenes 1983 (Biometrics 39:207), Alonzo & Pepe 2005 (JRSS C) and Kosinski & Barnhart 2003 (Biometrics) primary texts not opened here. Rotnitzky's sensitivity parameterisation is not confirmed in detail.
- No source found applying verification-bias methods to cloud-driven missingness in remote sensing.

## 6. Negative controls, placebo tests, known events and construct validity

### Takeaway
These answer the question that LCA cannot: does the key or the score respond to crop failure and not to something else? They cannot prove a key correct, but they can break a claim cheaply, and known-event tests supply the anchor on key quality that Section 4 needs.

### Cited Findings
- **Negative control outcome.** An outcome the exposure should not cause but which shares its common causes with the true outcome; an association signals bias. They are "a sensitive, but blunt, tool", detecting bias without showing its form or size. In practice controls are "only approximately U-comparable, at best" — [Lipsitch, Tchetgen Tchetgen & Cohen 2010, Epidemiology 21:383](https://pmc.ncbi.nlm.nih.gov/articles/PMC3053408/) [full text via reader tool].
- **A null is weak confirmation.** It suggests no bias only under perfect comparability [same source].
- **MTMM.** Campbell & Fiske 1959 use a traits-by-methods correlation matrix. Same-trait different-method correlations should be significantly above zero and large; they should exceed both different-trait different-method and different-trait same-method correlations — [SAGE Encyclopedia of Research Design](https://sk.sagepub.com/ency/edvol/embed/the-sage-encyclopedia-of-research-design-2e/chpt/convergent-discriminant-validation-by-multitrait) [abstract/snippet]. The design must be fully crossed, which limits use — [SAGE entry](https://sk.sagepub.com/ency/edvol/embed/researchdesign/chpt/multitrait-multimethod-matrix) [abstract/snippet].
- **Remote sensing does detect dated events in paddy.** Sentinel-1 typhoon workflows report 79–93% agreement for flood detection and 64–88% for lodging — [Wu et al., Typhoon Maria](https://agris.fao.org/search/en/records/65dfe0c10f3e94b9e5dd2ea3) [abstract/snippet]. Flood-affected rice was mapped with 85% overall accuracy, kappa 0.70, against ground surveys — [Typhoon Titli study](https://academic.hep.com.cn/fesci/EN/10.1007/s11707-019-0803-7) [abstract/snippet; attribution from search summary, confirm].

### Inferences
**Tests, by what they could show:**

| Test | Design | Pass means | Failure means |
|---|---|---|---|
| Known-event positive control (each key) | Difference-in-differences of key rate, event-hit vs nearby unhit plots, event season vs others | Key responds to severe events; gives an empirical J on those events | Key is not reading failure; stop using it as a key |
| Known-event test for the score | Does the pre-season score rank event-hit plots higher? Only meaningful if the model is meant to capture vulnerability | Some exposure-related skill | Sudden shocks may simply be unpredictable, so a fail is not decisive |
| Negative control pixels | Compute N on nearby non-paddy pixels (palm, forest, built-up) and test score against it | No link to crop-free pixels | Score tracks regional weather, sensor or cloud, not crop state |
| Placebo in space | Assign each plot the key of a distant plot in the same season, or permute by spatial block | AUC falls to 0.5 | Season-level or structural leakage |
| Placebo in time | Score from season t vs key from a much earlier season | Weaker than for the target season | Static plot traits may be the signal; compare with persistence |
| 2×2 MTMM | Traits: failure dip vs planting-date or timing; methods: radar, NDVI | Failure correlates across sensors above timing across sensors | Method variance or calendar dominates |

- **Links to the bound in Section 4.** A known-event J for N gives a concrete m_N to plug in, with no assumption of R ⊥ N | Y. Caveat: events are the easy, severe failures, so J on them likely exceeds J on ordinary failure (spectrum bias), which makes the implied AUC cap too tight.
- **Event dates must be independent of the keys.** Sentinel-1-derived flood maps share a source with R. Use government, news or gauge records. Rainfall is a cause, so it can define the exposed group but cannot define failure.
- **Binary rare events cap phi.** Phi depends on the two margins, so in MTMM use odds ratios or tetrachoric correlations, within season. The phi ceiling for a 3% and a 15% key is about 0.42, so comparing raw phi across pairs can mislead.
- **Spatial placebos and CIs are needed because of clustering.** Clustered ROC variance (below) or a spatial-block bootstrap should be standard across all of these. Pure pixel permutation is too easy a null with strong clustering.
- **What to claim:** "the score survived attempts to falsify". Not "validated".

### Gaps
- Campbell & Fiske 1959 (Psychological Bulletin 56:81) and Cronbach & Meehl 1955 are cited through secondary sources. No source found using a formal MTMM on satellite crop-failure proxies, nor negative control pixels in crop-loss evaluation, though the idea of invariant reference targets is familiar in remote sensing calibration.
- Clustered AUC: [Obuchowski 1997, Biometrics 53:567](https://www.lerner.ccf.org/quantitative-health/documents/clusteredROC_help.pdf) [abstract/snippet, via software help file] extends DeLong without specifying intra-cluster correlation structure. Original clusters are within patient. Using districts or grid blocks as clusters is my adaptation.

## 7. Using coarse aggregate labels: label proportions, ecological validation, downscaling

### Takeaway
A district-yield check tests only between-district and between-season skill, and is provably blind to the plot ranking inside a district. It is a necessary sanity check, reportable as such, but it says nothing about the model's core claim of ranking plots.

### Cited Findings
- **LLP.** Quadrianto et al. recover a classifier from group label proportions. "Key to our proposed solution is a conditional independence assumption", x ⊥ i | y, called "a crucial assumption"; the number of groups must be at least the number of classes, with full-rank proportions — [Quadrianto, Smola, Caetano & Le 2009, JMLR 10:2349](https://jmlr.org/papers/v10/quadrianto09a.html) [full text].
- **Ecological fallacy.** Robinson found state-level correlations can differ even in sign from individual ones, and concluded ecological correlations cannot substitute for individual ones. Later checking corrected one of his figures — [Ecological fallacy overview](https://en.wikipedia.org/wiki/Ecological_fallacy) [secondary source; primary not opened].
- **Fit rises with aggregation.** Scalable Crop Yield Mapper agreement rose from field r² = 0.45 to county r² = 0.69 against yield monitor data — [Stanford FSE](https://fse.fsi.stanford.edu/node/22165) [abstract/snippet; attribution from a search summary, confirm].
- **Scale transfer.** QDANN (Ma et al. 2024) trains on county statistics and imagery, applying domain adaptation to reach subfield without subfield labels, but validates against yield monitor records — [Ma et al. 2024, Remote Sensing of Environment](https://www.sciencedirect.com/science/article/abs/pii/S003442572400453X), [project page](https://gee-community-catalog.org/projects/qdann/) [abstract/snippet]. So training has no fine truth but evaluation does. County-scale models did relatively poorly on field-scale validation, especially for high-yielding fields, in a related thesis — [Stanford](https://purl.stanford.edu/gj825fq6518) [abstract/snippet].

### Inferences
- **Provably blind (simple proof).** Shuffle scores among plots within each district: every district mean stays the same, so district-mean correlation is unchanged, while plot ranking inside the district is destroyed. So the check cannot detect loss of plot-level skill, by construction (for failure shares above a threshold rather than means, it is close to blind). I suggest actually reporting this shuffled placebo beside the real result, since it shows readers the test's limit.
- **Simulated.** A score with no skill within districts, only district-level signal, gives within-district r ≈ 0 yet district-mean r of 0.97 or higher and plot-pooled r of 0.08–0.30 (40 districts, 500 plots each). High aggregate agreement is expected with nothing at plot level.
- **Making it as informative as possible.** Use within-district change between seasons (fixed effects). Use out-of-sample districts. Beat a rainfall-only or last-year benchmark. With few seasons, n is small, so report exact ranks and wide intervals. Any district-yield series must come from public statistics, and with few district-seasons a strong result would be weak evidence anyway.
- **Better use of aggregates.** Use them as a calibration check on rate: does predicted failure share match reported damage across districts? Or use high-versus-low damage districts as Hui-Walter populations, if that were ever attempted.
- **LLP is the wrong tool.** It is a training method, x|y changes across districts (soils, varieties, water), so the crucial assumption fails, and bag labels would need to be failure rates, which yield statistics do not directly give.

### Gaps
- No source found formally stating when aggregate agreement implies fine-scale skill. I believe no general result exists, but cannot demonstrate it.
- Robinson 1950 (American Sociological Review 15:351) primary not opened. Kück & de Freitas 2005 and Patrini et al. 2014 on LLP not read.

## 8. Applied examples in remote sensing and agriculture

### Takeaway
Remote sensing has applied LCA and triple collocation to land cover, damage and freeze/thaw, but I found no application of Hui-Walter, Bayesian LCA or CTC to crop failure or crop yield without ground truth. The closest yield studies still validate against some ground data.

### Cited Findings
- **LCA, land cover without reference data.** Foody 2022 predicts a full confusion matrix using LCA and gives per-pixel quality — [Remote Sensing 14:5380](https://www.mdpi.com/2072-4292/14/21/5380) [abstract/snippet; direct fetch returned 403]. Foody 2010 suggests LCA can estimate change extent without ground reference "if the underlying model is defined appropriately" — [RSE 2010](https://eprints.nottingham.ac.uk/2274/) [abstract/snippet].
- **Reference error at low abundance.** In the common case of change at ≤1% of area, reference error inflated estimated area by up to two orders of magnitude in realistic scenarios — [Foody 2013](https://nottingham-repository.worktribe.com/output/31609512) [search snippet only; page returned 403, confirm title and figure]. Accuracy, per-class results and areal extent can all be biased by ground data error — [Foody 2024, Geomatics](https://doaj.org/article/e42f64417d184eac803dfeeb0ede9284) [abstract/snippet].
- **CTC.** Applied to SMAP freeze/thaw at nine sites, using model, satellite and in-situ estimates — [Lyu et al. 2018](https://par.nsf.gov/servlets/purl/10085138) [full text].
- **TCCA.** Earthquake damage against ground surveys — [Pierdicca et al.](https://www.earth-prints.org/bitstream/2122/12123/4/TripleCollClassification2-5Settembre2016_v3.pdf) [full text]. Global land cover with relative error under 4% at continent level, using more than 15 million sample points — [Chen et al. 2023](https://ira.lib.polyu.edu.hk/bitstream/10397/105395/1/remotesensing-15-02255.pdf) [full text]. Note the scale of the reference data available there.
- **Yield with imperfect ground measures, smallholders.** Lobell et al. stress that ground estimates are subject to different measurement errors, so direct comparison is "not a straightforward test" of satellite yields. Self-reports explained under 1% of full-plot yield variation, and crop cuts about a quarter. Satellite yields explained about half on pure-stand plots above 0.10 ha — [Lobell et al., AJAE](https://web.stanford.edu/~mburke/papers/lobell_et_al_AJAE_2019.pdf) [text partly read]; [World Bank working paper version](https://documents1.worldbank.org/curated/en/556261522069698373/pdf/Eyes-in-the-sky-boots-on-the-ground-assessing-satellite-and-ground-based-approaches-to-crop-yield-measurement-and-analysis-in-Uganda.pdf) [abstract/snippet]. Regressions on crop-cut, full-plot and satellite yields gave similar production-factor coefficients [same]. Quality falls below about 0.10 ha — [Fondation FARM summary](https://fondation-farm.org/en/?p=3706) [secondary].
- **Reduced calibration.** VeRCYe claims yield estimates without ground calibration, based on crop simulations — [Agronomy for Sustainable Development 2024](https://link.springer.com/article/10.1007/s13593-024-00974-4) [abstract/snippet]. A NASA Harvest review notes reliable ground yield data is scarce or coarse in smallholder settings — [NASA Harvest](https://www.nasaharvest.org/news/reviewing-a-decade-of-research-on-satellite-based-yield-modeling-in-smallholder-agriculture) [secondary].

### Inferences
- **Precedent cuts both ways.** Chen, Pierdicca and Foody show these methods can work when keys are reasonably accurate and classes not too rare, usually with some ground data available to check them. None gives precedent for two weak keys with a 1–6% event and no check data.
- **Lobell's idea transfers.** Their second test asks whether different measures yield similar scientific relationships (yield response to inputs), a construct-validity check that avoids a truth set. For this project: do radar-based and NDVI-based failure rates respond similarly to rainfall or event exposure? This fits the Section 6 battery.
- **Evaluation without truth appears rare in yield work.** Most papers branded "no ground truth" mean no truth in training.

### Gaps
- No crop-failure LCA or CTC found despite targeted searching; absence from my searches is not proof. Crowdsourced land-cover uses of LCA (Foody et al. 2013, 2015) and index-insurance basis-risk evaluations (Benami et al. 2021, Flatnes et al. 2018) were not checked and could be useful leads, cited here from memory. The Sentinel-1 typhoon search found no study linking damage maps to insurance payouts.
- Conflict on discrepant analysis: [Naaktgeboren et al. 2013, BMJ](https://researchinformation.umcutrecht.nl/en/publications/value-of-composite-reference-standards-in-diagnostic-research/) discourage it, because re-testing only disagreeing cases inflates accuracy, and recommend fixing the combination rule in advance. An [arXiv paper](https://www.arxiv.org/pdf/1608.06677) finds it can sometimes be preferable. Both from abstract/snippet. See the recommendation below for how this applies.

## 9. Recommendation for the final-year report

### Takeaway
Do two things. First, AUC attenuation with a tipping-point table and baseline comparison, using the Menon/Sun identity. Second, a pre-specified falsification battery with known events, placebos and cloud diagnostics. Together they fit into three or four days and support honest, conditional claims. Treat Hui-Walter as a discussed-and-rejected option; do not make it a result.

### Cited Findings
- The identity and sign result that support method 1 — [Menon et al. 2015](https://proceedings.mlr.press/v37/menon15.pdf) [full text]; [Sun et al. 2024](https://academic.oup.com/biometrics/article/80/3/ujae063/7712597) [read via reader tool].
- The logic that supports method 2 — [Lipsitch et al. 2010](https://pmc.ncbi.nlm.nih.gov/articles/PMC3053408/) [full text via reader tool].
- The reasons to avoid leaning on LCA — [Pepe & Janes 2007](https://pubmed.ncbi.nlm.nih.gov/17085745/), [Albert & Dodd 2004](https://ideas.repec.org/a/bla/biomet/v60y2004i2p427-435.html) [abstract/snippet].
- Pre-specified rules for combining reference tests — [Naaktgeboren et al. 2013, BMJ](https://researchinformation.umcutrecht.nl/en/publications/value-of-composite-reference-standards-in-diagnostic-research/) [abstract/snippet].

### Inferences
**Do these (about 3–4 days):**

1. **Attenuation analysis, about 1–1.5 days.**
   - Spatial-block or cluster bootstrap CI for AUC_N and AUC_R, on identical plot-seasons.
   - Tipping-point table of true AUC against m, as in Section 4(b).
   - d′ pooled and within district-season, plus the implied cap, stated as conditional on R ⊥ N | Y.
   - Path check and AUC(S, N) within R+ and R−.
   - ΔAUC against persistence, district-mean and rainfall-only baselines on the NDVI key. This is the headline, as its sign has the strongest guarantee.
2. **Falsification battery, about 1.5–2 days.** Fix the pass/fail rules before seeing results.
   - Known-event difference-in-differences for each key, on a handful of dated floods or droughts from non-Sentinel records.
   - Non-paddy negative control pixels.
   - Spatial and temporal placebos.
   - Cloud checks from Section 5 (valid-label regression, AUC by clear-view tertile, tipping point on δ).

**If time remains (half a day each):** 2×2 MTMM table with odds ratios; train-on-N, test-on-R; manual inspection of about 100 flagged plots in high-resolution imagery; district-yield check with the shuffled-within-district placebo beside it, stated as necessary but not sufficient.

**Do not use as evidence:**

| Method | Status | Why |
|---|---|---|
| cleanlab to correct the test key | Invalid | Circular; a no-skill score can reach AUC about 0.74 (simulated) |
| Model as third key in LCA/CTC/TC | Invalid | Trained on R, so errors are dependent by construction |
| Classical TC on binary keys | Invalid | Assumptions violated automatically for binary data |
| Discrepant resolution (re-judging only disagreeing cases) | Invalid here | Inflates accuracy; adjudicator would be one of the keys or the model |
| "Both keys agree" AUC as headline | Misleading | Keeps only easy extreme cases, so spectrum effect inflates AUC. Fine as a labelled secondary figure with rule fixed in advance |
| Snorkel/Dawid-Skene with 2 keys | Not identified | Same as Hui-Walter without a population split |
| Bayesian LCA with dependence | Overkill | Priors would dominate, no data to set them, days of work to defend |
| LLP | Overkill and violated | Training tool; x\|y varies across districts |
| CTC | Not applicable | Needs a third independent system and returns only a ranking |

**Hui-Walter: discussed, not relied on.** A short section explaining that it is saturated, cannot test its assumptions, and that shared false positives would inflate failure estimates (the table in Section 1) shows understanding at little cost. If a supervisor wants it run, do it as a sensitivity illustration with a season or event-exposure split, report that it cannot be tested, and do not use its output in any headline.

**What these methods would and would not support:**

| Claim | Status |
|---|---|
| "The model ranks plots better than baseline B on an independent NDVI key, cluster bootstrap CI excluding 0; if NDVI errors are independent of scores given failure, the true sign is the same" | Supported if results come out that way |
| "A measured 0.52 is consistent with true AUC 0.73 only if at least about 9 in 10 NDVI flags are wrong; we cannot exclude that, and cannot exclude no skill" | Supported now, subject to the CI and base rate |
| "Given the key overlap, and if key errors are independent, true AUC is at most X" | Supported, conditional and derived, not published in this form |
| "Both keys respond to dated events; the score passes placebo tests" | Supported if results come out that way |
| "True AUC is X" / "The model predicts crop failure" (unqualified) | Not supported by any method here |
| "AUC 0.73 shows predictive skill" | Not supported; shows it reproduces the radar dip |
| "District yields validate the plot scores" | Not supported; only between-district agreement |

**Honest risk.** These methods may conclude that the data cannot separate a useful model from a useless one, or that the model captures radar-specific signal. That would be a valid and reportable finding for a final-year project, and more credible than a latent-class figure that looks like a solution. The only move that materially narrows the range is a small independent verification sample, even a few dozen plots of manually checked imagery or records, which would anchor m directly.

### Gaps
- Time estimates are my judgement, assuming the plot-season tables already exist and the student can gather dated events quickly. Assembling independent event records could overrun.
- All recommendations should be rerun with the real r, q, p and plot-season counts. If n₊ for the NDVI key is small after clustering, the AUC_N interval may be too wide to make method 1's comparisons informative, in which case the battery becomes the main evidence.
