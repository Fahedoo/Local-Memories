# Local Memories

Une application Windows pour garder et revoir ses Snapchat Memories sur son PC, sans abonnement de stockage.

![La galerie](docs/galerie.png)

## Télécharger

<img src="https://img.icons8.com/color/48/windows-11.png" width="16" height="16" alt="Windows"> **[Télécharger l'installateur](https://github.com/Fahedoo/local-memories/releases/latest/download/Installer-Local-Memories.exe)**
(Windows 10 version 1809 ou plus récent, ou Windows 11, en 64 bits)

<img src="https://cdn.simpleicons.org/apple/8E8E93" width="16" height="16" alt="Apple"> Version Mac bientôt disponible.



Ce petit fichier télécharge la dernière version (environ 160 Mo) et l'installe, sans droits administrateur.
Pour un PC sans Internet, prends plutôt `Local-Memories-Setup-….exe` sur la
[page des versions](https://github.com/Fahedoo/local-memories/releases/latest).

L'application n'est pas signée : Windows peut afficher « Windows a protégé votre ordinateur ». Clique sur
« Informations complémentaires », puis « Exécuter quand même ».

## Utiliser

### 1. Récupérer ses Memories chez Snapchat

L'export est gratuit. Le plus simple est de tout faire depuis ton PC :

1. Connecte-toi sur [accounts.snapchat.com](https://accounts.snapchat.com), puis clique sur **Mes données**.
   (Sur téléphone : ton profil, puis Réglages ⚙️, puis **Mes données**.)
2. Active **Exporter vos souvenirs** : c'est l'option qui ajoute tes photos et vidéos au fichier.
3. Clique sur **Demander uniquement des souvenirs**.
4. Choisis la période. Pour tout récupérer, désactive le filtre par date.
5. Vérifie l'adresse e-mail affichée, car c'est là que Snapchat te préviendra, puis clique sur **Envoyer**.
6. Attends l'e-mail de Snapchat. Il arrive en général sous 7 jours, parfois plus si tu as beaucoup de souvenirs.
7. Retourne dans **Mes données**, clique sur **Voir les exportations**, puis sur **Télécharger**.

À savoir :

- **Il peut y avoir plusieurs ZIP.** Télécharge-les tous, sinon il te manquera des souvenirs.
- **N'attends pas trop** pour les télécharger : l'export peut ne plus être disponible au bout d'un moment.
- **Prévois de la place** : il faut celle des ZIP, plus à peu près autant pour les souvenirs importés.
- **Ne supprime rien sur Snapchat** avant d'avoir vérifié que tout est bien dans Local Memories.

Les noms des boutons peuvent changer. En cas de doute, suis
[l'aide officielle de Snapchat](https://help.snapchat.com/hc/fr-fr/articles/7012305371156).

### 2. Les importer dans Local Memories

1. Ouvre Local Memories et clique sur **Importer**.
2. Dépose tous les ZIP en même temps, **sans les décompresser**.
3. C'est tout. Les ZIP d'origine ne sont jamais modifiés.

## Fonctions

- Galerie triée par mois, avec filtres par année, par mois, photos ou vidéos
- Vidéos lues directement, même en HEVC, avec aperçu au survol
- Textes et dessins ajoutés dans Snapchat affichés par-dessus les photos et vidéos
- Souvenirs « jour pour jour » des années passées
- Rewind : statistiques, calendrier et diaporama de chaque année
- Mises à jour proposées dans l'application

| Rewind | Visionneuse |
|---|---|
| ![Rewind](docs/rewind.png) | ![Visionneuse](docs/visionneuse.png) |

*Les images des captures sont générées, ce ne sont pas de vrais souvenirs.*

## Vie privée

Tes souvenirs restent sur ton PC. La seule connexion à Internet sert à chercher et télécharger les mises à jour sur
GitHub ; la vérification au démarrage se désactive dans la fenêtre « Importer ».

## Pour les développeurs

L'application est écrite en Python avec Qt (PySide6). L'interface est une page web servie en local, et les vidéos sont lues par Qt.

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python app\main.py
```

Les miniatures de vidéos et la conversion des formats rares demandent `ffmpeg.exe` dans `app/ffmpeg/`
(version « essentials » de [gyan.dev](https://www.gyan.dev/ffmpeg/builds/)) ou dans le PATH.

| Élément | Rôle |
|---|---|
| `local_memories.py` | Lecture de la bibliothèque et interface ; s'utilise aussi seul, dans un navigateur : `python local_memories.py <dossier>` |
| `app/` | Application Windows : fenêtre, lecteur vidéo, import des ZIP, mises à jour |
| `installer/` | Fabrication des installateurs : `python installer/build.py` (avec [Inno Setup 6](https://jrsoftware.org/isinfo.php)) |

Tests : `python app/test_importer.py` et `python app/test_updater.py`.

## Licence

Code sous licence [MIT](LICENSE). L'application installée contient aussi Qt, FFmpeg et d'autres logiciels libres, listés dans
[installer/LICENCES.txt](installer/LICENCES.txt).

Projet indépendant, ni affilié à Snap Inc. ni approuvé par elle.
