# Trained model

Unzip `layoutlmv3-billsahi.zip` from Notebook 2 here, so that this file exists:

```text
models/layoutlmv3-billsahi/config.json
```

Then install the model packages and start the app again:

```powershell
.venv\Scripts\python -m pip install -r backend\requirements-model.txt
```

Without a model, BillSahi reads bills with fixed rules. If the model cannot be loaded, it also uses the rules and writes the reason in the PowerShell window.
