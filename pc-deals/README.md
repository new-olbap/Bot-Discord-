# PC Deals

Lit tes alertes email Leboncoin, garde les PC gamer achetables à 70 % ou moins de leur prix de revente estimé, et les poste dans un salon Discord : titre, lien, prix, pièces, revente, marge, score, points à vérifier.

Aucun scraping : l'outil lit seulement les emails que Leboncoin t'envoie. Aucune installation avec pip : Python 3.10 ou plus suffit.

## Installation (une seule fois, environ 20 minutes)

### 1. Les alertes Leboncoin
1. Sur leboncoin.fr : catégorie **Informatique > Ordinateurs**, mot-clé `rtx 3060`, prix maximum, zone.
2. **Sauvegarder la recherche** (la cloche), puis vérifie que les **notifications par email** sont activées.
3. Recommence pour `rtx 3060 ti`, `rtx 3070`, `rtx 4060`, `rx 6600`, `rx 6650 xt`, `rx 6700 xt`.

### 2. Gmail
1. Crée un libellé `lbc-alertes`.
2. Crée un filtre : **De** contient `leboncoin` → **Appliquer le libellé** `lbc-alertes`.
3. Active la **validation en 2 étapes** sur ton compte Google, puis crée un **mot de passe d'application** sur https://myaccount.google.com/apppasswords. Google te donne 16 lettres : c'est ce mot de passe que l'outil utilise, pas ton vrai mot de passe Gmail.

### 3. Discord
Sur ton salon : clic droit > **Modifier le salon** > **Intégrations** > **Webhooks** > **Nouveau webhook** > **Copier l'URL**. Ne partage cette URL avec personne.

### 4. Le fichier `.env`
Dans le dossier `pc-deals`, copie `.env.example` en `.env` et remplis-le (adresse Gmail, mot de passe d'application, URL du webhook).

### 5. Essai
```
cd pc-deals
python -m unittest          # les tests doivent afficher OK
python pc_deals.py --essai  # lit tes alertes et affiche le résultat, sans poster ni marquer les emails comme lus
python pc_deals.py          # en vrai : poste sur Discord
```
Pour tester sur un email précis : dans Gmail, ouvre l'email puis **⋮ > Télécharger le message**, et lance `python pc_deals.py --eml chemin\vers\message.eml`.

### 6. Lancement automatique toutes les 20 minutes

**Windows** (dans un terminal, en remplaçant le chemin par le tien) :
```
schtasks /Create /SC MINUTE /MO 20 /TN "PC Deals" /TR "pyw C:\Users\TOI\first_code_python\pc-deals\pc_deals.py"
```
`pyw` lance le script sans ouvrir de fenêtre. Pour arrêter : `schtasks /Delete /TN "PC Deals"`.

**Home Lab (Linux)** : `crontab -e` puis ajoute
```
*/20 * * * * cd /chemin/vers/pc-deals && python3 pc_deals.py >> pc-deals.log 2>&1
```

## Régler l'outil
- **Salon des très bonnes affaires** : crée un webhook sur un second salon et colle son URL après `DISCORD_WEBHOOK_TOP=` dans le `.env`. Les PC notés 45 ou plus et les pièces à environ la moitié de leur valeur y vont, au lieu du salon habituel. Ligne vide ou absente : tout reste dans le même salon.
- **`prix.csv`** : les prix de revente. Les valeurs de départ sont **à vérifier**, corrige-les avec tes vraies ventes. Pour ajouter une carte graphique, ajoute une ligne, par exemple `gpu;rx 6600 xt;160`.
- **La veille** (dans `prix.csv`) : pour les écrans et périphériques. Une ligne `veille;mot-clé;prix maximum` : toute annonce avec ce mot-clé à ce prix ou moins est postée en bleu. Pense à créer l'alerte Leboncoin correspondante.
- **Les pièces seules** (en bas de `prix.csv`) : une ligne `piece;mot-clé;prix maximum;compatible avec`. Elles sont postées en violet, avec leur compatibilité. Les cartes graphiques et processeurs seuls utilisent les lignes `gpu` et `cpu`.
- **`.env`** : `SEUIL` (0.70 = 70 %) et `COUT_UPGRADE` (coût moyen de tes améliorations par PC).
- **Calcul** : revente estimée = base + carte graphique + processeur. Marge = revente − prix − coût des améliorations. Score = pourcentage d'économie par rapport à la revente, moins 10 points par point à vérifier.

## Ce que l'outil écarte ou signale

**Écarté (jamais posté)** : HS, en panne, pour pièces, ne démarre pas, écran noir, à réparer, PC portable, location, sans carte graphique, boîte vide, échange uniquement. Aussi : pas de carte graphique de la liste, ou un prix au-dessus de 70 % de la revente.

**Posté avec un ⚠️** :
- ancienne machine de minage (carte graphique usée) ;
- PC de marque HP, Dell, Lenovo ou Acer (carte mère et alimentation propriétaires, difficiles à améliorer et moins chers à la revente) ;
- envoi ou livraison uniquement (risque d'arnaque) ;
- prix sous 150 € (trop beau pour être vrai) ;
- processeur non indiqué.

## Avant d'acheter : à vérifier sur place
1. **Main propre uniquement**, paiement sur place. Refuse tout paiement hors Leboncoin, les « transporteurs » et les liens envoyés par message.
2. Demande au vendeur une **photo de l'intérieur** et une **capture de GPU-Z / CPU-Z**. Les titres mentent parfois : « 3060 » pour une 3050, ou une version portable.
3. Sur place, lance un **jeu ou un test de charge 10 minutes** (FurMark, Cinebench, ou ta clé USB de tests) et surveille les températures et les plantages.
4. Regarde l'**alimentation** : une marque inconnue ou trop faible pour la carte graphique, c'est à remplacer, donc à déduire de ton prix.
5. Négocie avec ce que tu as trouvé (pâte thermique sèche, poussière, alimentation bas de gamme).

## Limites connues
- Les emails d'alerte ne contiennent souvent que le titre et le prix. Le texte envoyé sur Discord est celui de l'email, pas la description complète de l'annonce (aller la chercher sur le site, ce serait du scraping). Un titre vague comme « PC gamer » ne sera donc pas détecté.
- L'outil relit les emails des 2 derniers jours, lus ou non. Si le PC reste éteint plus longtemps, les emails plus anciens sont ignorés.
- Les annonces écartées arrivent sur Discord dans un message silencieux, avec la raison. `journal.txt` contient le résultat (ou l'erreur) du dernier passage.
