# LinkIQ lexical risk model

Default operation uses a small versioned set of review signals for deep subdomains, internationalized hostnames, length and sensitive phrases. These are possible review cues, never a guarantee of safety. Only a moderator can block a link.

The optional logistic regression baseline is **shadow-only**. No trained weights, licensed dataset or production evaluation are supplied. Prepare a locally authorized CSV with columns url, label, domain_group and split. Use labels 0 and 1, group related hostnames by registrable domain, and assign disjoint train and test partitions chronologically. Keep both labels in each partition. Document collection dates, licenses, class balance and label quality. Exclude private query strings and credentials.

Run `python -m app.commands.train input.csv model.json` with a new output filename. The deterministic trainer checks duplicate labels and group overlap, then writes weights, feature order, model identifier and held-out confusion matrix, precision, recall and F1 at 0.5. Matrix rows represent actual classes and columns represent predictions. Training uses only lexical URL features. No web requests are made.

Set RISK_MODEL to the local JSON path and restart. Creation and destination changes store the maximum shadow score across destinations. Missing or malformed artifacts yield unknown model risk. Unset the path or restore a previous artifact and restart to roll back. Existing records keep the assessment from their last destination change.

The test fixture is synthetic and checks plumbing only. Independent evaluation, calibration, drift monitoring, scheduled rescans, model comparisons and policy threshold validation remain outstanding. Do not use this baseline for automated blocking.
