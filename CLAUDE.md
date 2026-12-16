# Secretum — instructions du projet pour Claude

Secretum est un outil local pour macOS. Il neutralise les contenus confidentiels du promoteur (neutralise) et pseudonymise les données personnelles (pseudonymise) dans les documents d'études cliniques, pour que la version obtenue puisse être traitée hors de l'environnement maîtrisé puis rétablie (restore). Il est publié en open source sous licence EUPL-1.2. La spécification des exigences est `docs/validation/SRS.md` : elle fait référence pour toute modification.

## Règles impératives (à ne jamais enfreindre)

1. **Aucune donnée réelle, jamais.** Utiliser uniquement l'étude fictive `STUDY-99` : noms, dates et centres synthétiques générés pour les tests. Ne jamais demander, ouvrir ni coller un document d'étude réel, une liste réelle, une mapping table ou un journal réel. Si un fichier semble réel, s'arrêter et le signaler.
2. **Le modèle ne décide jamais.** La détection peut s'appuyer sur un modèle (eds-pseudo, ou Ollama pour les propositions). Le remplacement, le restore et les contrôles (check) doivent être du code déterministe. Un agent ne doit jamais pouvoir :
   - valider une denylist ;
   - lever un check bloquant ;
   - rétablir des valeurs (restore) ;
   - supprimer une mapping table.
3. **Aucun accès réseau à l'exécution.** Tout accès réseau pendant l'exécution est une anomalie : aucun appel sortant, aucune télémétrie, aucune mise à jour automatique. Deux exceptions :
   - Ollama sur `127.0.0.1:11434` ;
   - un téléchargement unique de modèle, fait explicitement par l'installateur.

   Le module de reconnaissance des adresses électroniques de Presidio télécharge la liste publique des suffixes de domaines au premier usage (via tldextract). Livrer une copie locale de cette liste et désactiver le téléchargement.
4. **Aucune valeur d'origine ne sort du dossier de données.** Les valeurs d'origine n'apparaissent jamais dans les journaux, rapports, messages d'erreur, exceptions, fichiers temporaires ou instantanés de test. Les mapping tables et les clés de dates ne sont pas chiffrées par l'outil (décision du 16 décembre 2026) : comme les listes, elles ont le statut de documents confidentiels, protégées par FileVault et par les droits du dossier de données (SRS, SR-01 et SR-02).
5. **Licences.** N'utiliser que des dépendances compatibles avec l'EUPL-1.2. Aucun code sous AGPL (par exemple PyMuPDF). Consigner chaque nouvelle dépendance, avec sa version et sa licence, dans `docs/validation/components.md`.
6. **Langue.** Tout le projet est rédigé en anglais : code, commentaires, messages de la ligne de commande, documentation, documents de validation, noms de fichiers et de dossiers. Orthographe britannique (neutralise, pseudonymise). Seul ce fichier d'instructions pour Claude est en français ; ce que Claude écrit dans le dépôt reste en anglais.

## Vocabulaire

| Terme | Sens |
| --- | --- |
| neutralise | remplacer les éléments confidentiels du promoteur (C2) |
| pseudonymise | remplacer les données personnelles (C3), de façon réversible |
| anonymise | irréversible ; hors périmètre, ne jamais le revendiquer |
| denylist | termes à toujours remplacer (liste noire) |
| allowlist | termes à ne jamais remplacer (liste blanche) |
| mapping table | table de correspondance code ↔ valeur d'origine, pour un run |
| run | un traitement d'un fichier |
| restore | réinsérer les valeurs d'origine dans un texte revenu de l'extérieur |
| check | contrôle indépendant après le run ; bloque l'export en cas d'échec |

Les codes ont la forme `{SPONSOR}`, `{PRODUCT}`, `{STUDY}`, `{SITE_01}`, `{INVESTIGATOR_03}` ou `{PATIENT_0012}`. Une même valeur reçoit toujours le même code au sein d'un run. La denylist de l'étude fixe les codes des termes propres à l'étude.

## Organisation du dépôt

```
src/secretum/
  cli.py            point d'entrée : propose | neutralise | check | restore | purge
  io/               lecture/écriture docx, xlsx, csv, texte (conserver mise en forme, parties masquées, métadonnées)
  detect/           denylist, allowlist, patterns (regex), presidio (+ spaCy fr), edspseudo (optionnel, v1.1)
  propose/          propositions de denylist/allowlist par Ollama (suggestions seulement)
  replace/          codes, mapping, dates (décalage par participant, v1.1)
  restore.py, check.py, report.py, auth.py (confirmation Touch ID des gestes humains), runlog.py
tests/              unit/, integration/, fixtures/study99/ (fictif uniquement)
integrations/       anythingllm/agent-skills/secretum-{propose,neutralise,check}/handler.js
                    macos/quick-actions/ (clic droit dans le Finder, créé par l'installateur)
docs/user-guide/    documentation d'utilisation versionnée
docs/validation/    VMP.md, SRS.md, risk-assessment.md, traceability.csv, components.md,
                    test-protocols/, test-reports/, deviations/
scripts/install.sh  installation par uv dans ~/.local/bin, création de la Quick Action, sans droits administrateur
```

Les données d'exécution sont hors du dépôt, dans `~/IA/Secretum/` :
- `common/` contient les listes communes à toutes les études ;
- `<STUDY>/` contient `denylist.txt`, `allowlist.txt`, `proposals/`, `history/` et `runs/<date>_R<nnnn>/` (avec `mapping.json`, `date-keys.json`, `report.md` et le fichier de revue `review.xlsx`, supprimé avec le run) ;
- `logs/` contient le journal des runs.

Ne jamais écrire de données d'exécution dans le dépôt.

## Commandes

```
uv sync                         # installer l'environnement de développement
uv run pytest -q                # tous les tests, sortie réduite
uv run pytest -q tests/unit/test_codes.py::test_stable_codes   # un seul test
uv run ruff check . && uv run ruff format --check .
uv run secretum --help
```

Pendant une correction, ne relancer que les tests en échec. Lancer la suite complète avant de déclarer une tâche terminée.

## Traçabilité (validation)

- Chaque exigence porte un identifiant dans `SRS.md` :
  - `FR-xx` pour les exigences fonctionnelles ;
  - `TR-xx` pour les exigences techniques ;
  - `SR-xx` pour les exigences de sécurité.
- Chaque test qui vérifie une exigence porte `@pytest.mark.req("FR-20")`.
- Mettre à jour `docs/validation/traceability.csv` dans la même modification que le test.
- Toute modification de comportement met à jour ensemble la SRS, les tests, la matrice de traçabilité et le user guide. Ne jamais en mettre à jour un seul.
- Les critères d'acceptation figurent dans `VMP.md`. Ne pas assouplir un test ou un seuil pour le faire passer : consigner plutôt un écart dans `docs/validation/deviations/`.

## Méthode de travail (pour limiter la consommation de jetons)

- Traiter une seule tâche par session et indiquer les identifiants d'exigences de la SRS qu'elle couvre.
- Pour un lot ou une modification touchant plusieurs fichiers, commencer en mode plan (plan mode) : proposer un plan court et attendre l'accord.
- Ne lire que les fichiers nécessaires. Ne pas ouvrir en entier les gros jeux de test (fixtures) ni les journaux ; utiliser `head` ou des recherches ciblées.
- Garder une sortie de test courte (`-q`, `--tb=short`).
- Préférer de petites modifications relues. Ne pas reformater le code sans rapport avec la tâche.
- Quand une décision n'est pas couverte par la SRS, demander. Ne rien supposer sur la détection, le restore, la protection des données ou les checks.

## Périmètre de la v1.0 (mode léger)

La v1.0 couvre U1 (neutraliser les documents du promoteur et les rétablir) et U4 (contrôler avant envoi). La détection repose sur la denylist, des expressions régulières (regex) et Presidio avec le modèle français de spaCy. Elle n'utilise ni PyTorch, ni eds-pseudo, ni compte Hugging Face. Le décalage des dates, le module eds-pseudo et les tables de participants arrivent en v1.1. L'interface de relecture dans le navigateur arrive en v1.2, et le serveur MCP en v2.0. Ne pas intégrer en v1.0 des fonctions prévues en v1.1 ou après sans modification de la SRS.

## Piège Word (.docx)

Word découpe un même mot ou un même code en plusieurs segments (`w:r`), à cause de la mise en forme, du correcteur orthographique ou de l'historique des révisions. Ne jamais remplacer le texte segment par segment, et ne jamais réécrire des paragraphes entiers. Reconstituer le texte de chaque paragraphe avec une table des positions de segments, détecter sur le texte reconstitué, puis répartir chaque remplacement sur les segments concernés en conservant la mise en forme du premier. Traiter explicitement les modifications suivies (`w:ins`, `w:del`), les champs, les liens hypertextes, les commentaires, les en-têtes et les pieds de page. L'étape de check analyse le XML brut de chaque partie du document.

## Conventions de code

- Python 3.12 ou plus récent, typé (`mypy --strict` sur `src/`), ruff pour l'analyse et la mise en forme.
- Chaque fichier source commence par cet en-tête :

  ```
  # SPDX-License-Identifier: EUPL-1.2
  # Copyright (c) Fabien Leclercq
  ```
- Utiliser des fonctions pures pour la détection et le remplacement. Isoler les entrées-sorties et le code propre à macOS (Touch ID, FileVault, Vision, Quick Actions) derrière de petites interfaces, pour qu'un portage sous Windows reste possible.
- En cas d'erreur, l'outil se met en sécurité : dans le doute, bloquer l'export et expliquer pourquoi, sans jamais reprendre une valeur d'origine.
