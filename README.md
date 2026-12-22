# Local Memories

Une application Windows pour garder et revoir ses Snapchat Memories sur son PC, sans abonnement de stockage.

![La galerie](docs/galerie.png)

## Télécharger

<img src="https://img.icons8.com/color/48/windows-11.png" width="16" height="16" alt="Windows"> **[Télécharger l'installateur](https://github.com/Fahedoo/local-memories/releases/latest/download/Installer-Local-Memories.exe)**
(Windows 10 version 1809 ou plus récent, ou Windows 11, en 64 bits)

<img src="https://cdn.simpleicons.org/apple/FFFFFF" width="16" height="16" alt="Apple"> Version Mac bientôt disponible.



Ce petit fichier télécharge la dernière version (environ 160 Mo) et l'installe, sans droits administrateur.
Pour un PC sans Internet, prends plutôt `Local-Memories-Setup-….exe` sur la
[page des versions](https://github.com/Fahedoo/local-memories/releases/latest).

L'application n'est pas signée : Windows peut afficher « Windows a protégé votre ordinateur ». Clique sur
« Informations complémentaires », puis « Exécuter quand même ».

## Utiliser

1. Demande l'export de tes données à Snapchat, en incluant les Memories, puis télécharge les fichiers ZIP.
2. Ouvre Local Memories et dépose tous les ZIP dans la fenêtre.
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
