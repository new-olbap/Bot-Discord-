# Faire le tour de Leboncoin avec Claude in Chrome

À lancer toi-même, quand tu veux (par exemple matin et soir), dans **Claude in Chrome** sur ton PC. C'est l'extension Claude pour Google Chrome ; pour Edge, vérifie qu'elle est proposée. L'IA navigue dans ton navigateur à vitesse humaine. Ça reste contraire aux conditions d'utilisation de Leboncoin, même si le risque est faible à ce rythme : ne la lance pas en boucle. La surveillance en continu, ce sont les alertes email et `pc_deals.py` qui s'en chargent.

Copie-colle la consigne ci-dessous. Mets à jour les prix si tu modifies `prix.csv`.

---

Va sur leboncoin.fr, catégorie **Informatique > Ordinateurs**. Recherche `pc gamer`, prix maximum **450 €**, autour de **[TA VILLE] dans un rayon de [X] km**, tri **plus récentes**. Regarde les **2 premières pages** de résultats, puis refais la même chose avec `tour gaming`.

Pour chaque annonce qui semble être un PC fixe complet, ouvre-la et lis la description. Trouve la carte graphique et le processeur.

**Prix de revente estimés** (PC complet après mes améliorations SSD et 16 Go de RAM) : base 200 € + carte graphique + processeur.
- Cartes graphiques : RTX 3060 Ti 200, RTX 3060 170, RTX 3070 230, RTX 4060 210, RX 6700 XT 210, RX 6650 XT 170, RX 6600 140, RTX 2070 Super 190, RTX 2070 160, RTX 2060 Super 150, RTX 2060 120, GTX 1080 130, GTX 1660 Ti 100, GTX 1660 Super 90, GTX 1660 80, GTX 1070 80, RX 580 60, GTX 1650 55, GTX 1060 50, RX 570 45.
- Processeurs : Ryzen 5 5600 80, Ryzen 5 3600 50, i5 12400F 90, i5 10400F 50, inconnu 40.

**Écarte** : PC sans une des cartes graphiques ci-dessus, HS, en panne, pour pièces, ne démarre pas, écran noir, à réparer, PC portable, location, sans carte graphique, et tout prix au-dessus de **70 %** de la revente estimée.

**Signale avec ⚠️** : ancienne machine de minage ; PC de marque HP, Dell, Lenovo ou Acer (pièces propriétaires) ; envoi ou livraison uniquement (risque d'arnaque) ; prix sous 150 € ; processeur non indiqué ; photos qui ne montrent pas l'intérieur.

**Calcule** : marge = revente − prix − 50 € (mes améliorations) ; score = 100 × (1 − prix / revente), moins 10 points par ⚠️.

**Rends-moi un tableau** trié par score : titre, prix, lien, carte graphique, processeur, revente, marge, score, ⚠️, et un résumé de la description en une phrase.

**Règles** : ne contacte aucun vendeur, n'envoie aucun message, n'achète rien, ne change aucun réglage de mon compte. Prends ton temps entre les pages. Si Leboncoin affiche un captcha ou un blocage, arrête-toi et dis-le-moi, sans essayer de le contourner.
