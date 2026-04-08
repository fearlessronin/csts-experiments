# UNSW Split Pathology Report

- 30s: train benign=72565, train malicious=29037, test benign=19999, test malicious=47736, viable=True
- 60s: train benign=31329, train malicious=19472, test benign=2706, test malicious=31162, viable=True
- 300s: train benign=6007, train malicious=4153, test benign=0, test malicious=6774, viable=False
- 900s: train benign=1999, train malicious=1388, test benign=0, test malicious=2258, viable=False

- Invalid scales: [300, 900]
- Broader issue: train remains class-viable; failure is concentrated in the test region for 300s and 900s
