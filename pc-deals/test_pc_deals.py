"""Lancer : python -m unittest   (depuis le dossier pc-deals)"""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pc_deals
from pc_deals import (analyser, charger_prix, detecter, evaluer, extraire_annonces, message_discord,
                      messages_recap, raison)

PRIX = charger_prix()


class TestDetection(unittest.TestCase):
    def test_ecritures_variees(self):
        cas = {
            "PC Gamer RTX 3060 Ryzen 5 5600 16Go": ("rtx 3060", "ryzen 5 5600"),
            "pc gamer rtx3060ti r5 3600": ("rtx 3060 ti", "ryzen 5 3600"),
            "Tour gaming i5-12400F + RX 6700XT": ("rx 6700 xt", "i5 12400f"),
            "PC fortnite 3070 / intel core i5 10400f": ("rtx 3070", "i5 10400f"),
            "Ordi gamer Ryzen 5600X RTX 4060": ("rtx 4060", "ryzen 5 5600"),
        }
        for texte, (gpu, cpu) in cas.items():
            self.assertEqual(detecter(texte, PRIX), {"gpu": gpu, "cpu": cpu}, texte)

    def test_pas_de_confusion(self):
        self.assertEqual(detecter("PC RTX 3060 Ti", PRIX)["gpu"], "rtx 3060 ti")
        self.assertIsNone(detecter("PC GTX 970 i5 9400f", PRIX)["gpu"])
        self.assertIsNone(detecter("PC RX 5600 XT", PRIX)["cpu"])  # pas un Ryzen 5600
        self.assertIsNone(detecter("PC gamer 580 €", PRIX)["gpu"])  # un prix n'est pas une RX 580
        self.assertEqual(detecter("PC RX580 8Go", PRIX)["gpu"], "rx 580")
        self.assertEqual(detecter("PC GTX 1660 Super", PRIX)["gpu"], "gtx 1660 super")
        self.assertEqual(detecter("PC GTX 1660 Ti", PRIX)["gpu"], "gtx 1660 ti")
        self.assertEqual(detecter("PC GTX 1660 6Go", PRIX)["gpu"], "gtx 1660")
        self.assertEqual(detecter("PC RTX 2070 Super", PRIX)["gpu"], "rtx 2070 super")
        self.assertEqual(detecter("PC RTX 2070", PRIX)["gpu"], "rtx 2070")
        self.assertEqual(detecter("PC i5 6600 GTX 1060", PRIX)["gpu"], "gtx 1060")  # pas une RX 6600
        self.assertEqual(detecter("PC Ryzen 5 7600 RTX 4070", PRIX), {"gpu": "rtx 4070", "cpu": "ryzen 5 7600"})
        self.assertEqual(detecter("PC RTX 3070 Ti i7-12700K", PRIX), {"gpu": "rtx 3070 ti", "cpu": "i7 12700k"})
        self.assertEqual(detecter("PC RX 6800 XT Ryzen 7 5800X3D", PRIX), {"gpu": "rx 6800 xt", "cpu": "ryzen 7 5800x3d"})
        self.assertEqual(detecter("PC RTX 4070 Super Ryzen 5800X", PRIX), {"gpu": "rtx 4070 super", "cpu": "ryzen 7 5800x"})


class TestScore(unittest.TestCase):
    def annonce(self, titre, prix):
        return {"id": "1", "lien": "x", "titre": titre, "prix": prix, "description": ""}

    def test_bonne_affaire(self):
        r = evaluer(self.annonce("PC gamer RTX 3060 Ryzen 5 5600", 300), PRIX)
        self.assertEqual(r["revente"], 200 + 170 + 80)
        self.assertEqual(r["marge"], 450 - 300 - 50)
        self.assertEqual(r["score"], 33)  # 300/450 = 67 % -> 33 points
        self.assertEqual(r["alertes"], [])

    def test_trop_cher(self):
        self.assertIsNone(evaluer(self.annonce("PC RTX 3060 Ryzen 5 5600", 350), PRIX))  # 78 %

    def test_exclusions(self):
        for titre in ["PC RTX 3070 HS", "PC portable RTX 3060", "PC RTX 3060 pour pièces", "PC gamer i5 10400f"]:
            self.assertIsNone(evaluer(self.annonce(titre, 150), PRIX), titre)

    def test_alertes_baissent_le_score(self):
        r = evaluer(self.annonce("PC HP Omen RTX 3070 ancienne rig de minage", 200), PRIX)
        self.assertEqual(len(r["alertes"]), 3)  # marque, minage, processeur inconnu
        self.assertEqual(r["score"], round(100 * (1 - 200 / 470)) - 30)


class TestVeille(unittest.TestCase):
    def annonce(self, titre, prix):
        return {"id": "1", "lien": "x", "titre": titre, "prix": prix, "description": ""}

    def test_veille(self):
        r = analyser(self.annonce("Ecran MSI 27 pouces 144 Hz", 60), PRIX)
        self.assertEqual((r["veille"], r["prix_max"]), ("écran 144hz", 90))
        self.assertIn("Veille", str(message_discord(r)))
        self.assertIsNone(analyser(self.annonce("Ecran 144Hz", 120), PRIX))      # trop cher
        self.assertIsNone(analyser(self.annonce("Souris gamer HS", 5), PRIX))     # en panne
        self.assertIsNone(analyser(self.annonce("Bureau en bois", 20), PRIX))     # rien à voir

    def test_pc_prioritaire(self):
        r = analyser(self.annonce("PC gamer RTX 3060 Ryzen 5 5600 + clavier razer", 300), PRIX)
        self.assertNotIn("veille", r)


class TestPieces(unittest.TestCase):
    def annonce(self, titre, prix, categorie="accessoires_informatique"):
        return {"id": "1", "lien": "x", "titre": titre, "prix": prix, "description": titre, "categorie": categorie}

    def test_pieces_reconnues(self):
        for titre, prix, nom in [
            ("MSI RTX 3060 Ventus 12Go", 100, "rtx 3060"), ("Carte graphique RTX 3070 pour PC gamer", 150, "rtx 3070"),
            ("Processeur AMD Ryzen 5 5600", 50, "ryzen 5 5600"), ("RAM Corsair Vengeance DDR4 16 Go", 60, "ddr4 16go"),
            ("Carte mère MSI B550 Tomahawk", 55, "b550"), ("Alimentation PC Corsair 750W", 40, "alim 750w"),
        ]:
            r = analyser(self.annonce(titre, prix), PRIX)
            self.assertEqual((r or {}).get("piece"), nom, titre)
            self.assertIn(r["compatible"], str(message_discord(r)))
        self.assertIn("AM4", analyser(self.annonce("Processeur Ryzen 5 5600", 50), PRIX)["compatible"])

    def test_piece_jamais_notee_comme_un_pc(self):
        a = self.annonce("Carte graphique RTX 3060", 250, "ordinateurs")
        self.assertIsNone(analyser(a, PRIX))  # 250 € serait une bonne affaire pour un PC, pas pour la carte seule
        self.assertIn("max 119 €", raison(a, PRIX))

    def test_carte_seule_sans_le_mot_carte(self):
        """Titres de vraies annonces, notées à tort comme des PC : les liens des emails ne donnent pas la bonne catégorie."""
        for cat in ("ordinateurs", "vi"):
            for titre, prix in [("MSI Radeon rx 580 8gb", 70), ("Gigabyte RTX 2060 Super 8Go", 200)]:
                a = self.annonce(titre, prix, cat)
                self.assertIsNone(analyser(a, PRIX), titre)
                self.assertIn("seul", raison(a, PRIX))

    def test_pc_reste_un_pc(self):
        for titre, cat in [("PC gamer carte graphique RTX 3060 Ryzen 5 5600", "accessoires_informatique"),
                           ("Processeur Ryzen 5 5600 RTX 3060 tour complète", "ordinateurs"), ("Tour RTX 3060", "ordinateurs"),
                           ("RTX 3060 Ryzen 5 5600 16Go", "vi"), ("Ordi gamer RTX 3060", "vi")]:
            self.assertIn("revente", analyser(self.annonce(titre, 250, cat), PRIX), titre)

    def test_pieces_ecartees(self):
        for titre in ["RAM DDR4 16Go SODIMM", "Barrette DDR4 32Go ECC", "Waterblock RTX 3080", "Carte graphique RTX 3060 HS"]:
            self.assertIsNone(analyser(self.annonce(titre, 40), PRIX), titre)

    def test_grille_sans_colonne_en_trop(self):
        lignes = [l for l in (pc_deals.ICI / "prix.csv").read_text(encoding="utf-8").splitlines() if not l.startswith("#")]
        self.assertEqual([l for l in lignes if l.count(";") > 3], [])
        self.assertIn("DDR4", PRIX["compatible"]["i5 12400f"])

    def test_ecran_reste_en_veille(self):
        self.assertEqual(analyser(self.annonce("Ecran 144hz", 60), PRIX)["veille"], "écran 144hz")


class TestSalonTop(unittest.TestCase):
    ANNONCES = [("PC gamer RTX 3060 Ryzen 5 5600", 200, "ordinateurs", True),   # 44 % de la revente
                ("PC gamer RTX 3060 Ryzen 5 5600", 300, "ordinateurs", False),  # 67 %
                ("Carte graphique RTX 3060", 80, "accessoires_informatique", True),
                ("Carte graphique RTX 3060", 110, "accessoires_informatique", False),
                ("Carte graphique RTX 3060", 30, "accessoires_informatique", False),  # trop beau : arnaque ?
                ("Clavier mécanique", 5, "accessoires_informatique", False)]

    def lancer(self, env):
        annonces = [{"id": str(i), "lien": "x", "titre": t, "prix": p, "description": "", "categorie": c}
                    for i, (t, p, c, _) in enumerate(self.ANNONCES)]
        with tempfile.TemporaryDirectory() as d, mock.patch.object(pc_deals, "lire_env", return_value=env), \
                mock.patch.object(pc_deals, "charger_prix", return_value=PRIX), \
                mock.patch.object(pc_deals, "ICI", Path(d)), \
                mock.patch.object(pc_deals, "lire_gmail", return_value=(annonces, lambda: None)), \
                mock.patch.object(pc_deals, "poster_discord") as poster, \
                mock.patch("time.sleep"), mock.patch("builtins.print"):
            pc_deals.main([])
        return [c.args[0] for c in poster.call_args_list]

    def test_deux_salons(self):
        salons = self.lancer({"DISCORD_WEBHOOK_URL": "normal", "DISCORD_WEBHOOK_TOP": "top"})
        self.assertEqual((salons.count("top"), salons.count("normal")), (2, 4))

    def test_sans_second_salon(self):
        for env in ({"DISCORD_WEBHOOK_URL": "normal"}, {"DISCORD_WEBHOOK_URL": "normal", "DISCORD_WEBHOOK_TOP": ""}):
            self.assertEqual(self.lancer(env), ["normal"] * 6)


class TestRecap(unittest.TestCase):
    def annonce(self, titre, prix, id_="1"):
        return {"id": id_, "lien": f"https://lbc/{id_}", "titre": titre, "prix": prix, "description": ""}

    def test_raisons(self):
        self.assertIn("aucune pièce", raison(self.annonce("Pc gamer", 450), PRIX))
        self.assertIn("max 315 €", raison(self.annonce("PC RTX 3060 Ryzen 5 5600", 340), PRIX))
        self.assertIn("hs", raison(self.annonce("PC RTX 3060 HS", 100), PRIX))
        self.assertIn("prix", raison(self.annonce("PC RTX 3060", None), PRIX))

    def test_messages_sous_la_limite_discord(self):
        msgs = messages_recap([self.annonce("Pc gamer " + "x" * 300, 450, str(i)) for i in range(60)], PRIX)
        self.assertGreater(len(msgs), 1)
        self.assertTrue(all(len(m["content"]) <= 2000 for m in msgs))
        self.assertEqual(sum(m["content"].count("https://lbc/") for m in msgs), 60)

    def test_deux_passages(self):
        """Même annonce dans deux emails : un seul message, et rien au passage suivant."""
        bonne, vague = self.annonce("PC RTX 3060 Ryzen 5 5600", 300, "1"), self.annonce("Pc gamer", 450, "2")
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(pc_deals, "lire_env", return_value={"DISCORD_WEBHOOK_URL": "x"}), \
                mock.patch.object(pc_deals, "charger_prix", return_value=PRIX), \
                mock.patch.object(pc_deals, "ICI", Path(d)), \
                mock.patch.object(pc_deals, "lire_gmail", return_value=([bonne, bonne, vague], lambda: None)), \
                mock.patch.object(pc_deals, "poster_discord") as poster, \
                mock.patch("time.sleep"), mock.patch("builtins.print"):
            pc_deals.main([])
            self.assertEqual(poster.call_count, 2)  # la bonne affaire + le récapitulatif
            pc_deals.main([])
            self.assertEqual(poster.call_count, 2)
            vague["prix"] = 400  # baisse de prix : on en reparle
            pc_deals.main([])
            self.assertEqual(poster.call_count, 3)


class TestEmail(unittest.TestCase):
    def test_extraction(self):
        html = """<p>Nouvelles annonces pour votre recherche</p>
        <a href="https://click.example.com/?u=https%3A%2F%2Fwww.leboncoin.fr%2Fad%2Fordinateurs%2F2891234567">
          <img src="x.jpg"></a>
        <a href="https://www.leboncoin.fr/ad/ordinateurs/2891234567">PC Gamer RTX 3060 Ryzen 5 5600</a>
        <span>1 050 €</span><span>Lyon 69003</span>
        <a href="https://www.leboncoin.fr/ordinateurs/2899999999.htm">Tour RX 6600</a><span>250 €</span>
        <a href="https://www.leboncoin.fr/compte/desinscription">Se désinscrire</a><p>HP partenaires</p>"""
        a, b = extraire_annonces(html)
        self.assertEqual((a["id"], a["titre"], a["prix"]), ("2891234567", "PC Gamer RTX 3060 Ryzen 5 5600", 1050))
        self.assertIn("Lyon", a["description"])
        self.assertEqual((b["id"], b["prix"], b["categorie"]), ("2899999999", 250, "ordinateurs"))
        self.assertNotIn("HP", b["description"])  # le pied de page n'est pas collé à l'annonce


if __name__ == "__main__":
    unittest.main()
