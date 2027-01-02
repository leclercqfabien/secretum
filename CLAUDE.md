# Secretum — instructions du projet pour Claude

Secretum est un outil local pour macOS. Il neutralise les contenus confidentiels du promoteur (neutralise) et pseudonymise les données personnelles (pseudonymise) dans les documents d'études cliniques, pour que la version obtenue puisse être traitée hors de l'environnement maîtrisé puis rétablie (restore). Il est publié en open source sous licence EUPL-1.2. La spécification des exigences est `docs/validation/SRS.md` : elle fait référence pour toute modification.

## Règles impératives (à ne jamais enfreindre)

1. **Aucune donnée réelle, jamais.** Utiliser uniquement les études fictives du jeu de test (un dossier par étude : `tests/fixtures/study99/`, `tests/fixtures/ortolan/`, `tests/fixtures/calanque/` et `tests/fixtures/marjolaine/`) : noms, dates et centres inventés pour les tests. Ne jamais demander, ouvrir ni coller un document d'étude réel, une liste réelle, une mapping table ou un journal réel. Si un fichier semble réel, s'arrêter et le signaler.
2. **Le modèle ne décide jamais.** La détection peut s'appuyer sur un modèle (eds-pseudo, ou Ollama pour les propositions). Le remplacement, le restore et les contrôles (check) doivent être du code déterministe. Un agent ne doit jamais pouvoir :
   - valider une denylist ;
   - lever un check bloquant ;
   - rétablir des valeurs (restore) ;
   - supprimer une mapping table.
3. **Aucun accès réseau à l'exécution.** Tout accès réseau pendant l'exécution est une anomalie : aucun appel sortant, aucune télémétrie, aucune mise à jour automatique. Deux exceptions :
   - Ollama sur `127.0.0.1:11434` ;
   - un téléchargement unique de modèle, fait explicitement par l'installateur.

   Le module de reconnaissance des adresses électroniques de Presidio télécharge la liste publique des suffixes de domaines au premier usage (via tldextract). Livrer une copie locale de cette liste et désactiver le téléchargement.
4. **Aucune valeur d'origine ne sort du dossier de données.** Les valeurs d'origine n'apparaissent jamais dans les journaux, rapports, messages d'erreur, exceptions, fichiers temporaires ou instantanés de test. Les mapping tables et les clés de dates ne sont pas chiffrées par l'outil (décision du 16 décembre 2026) : comme les listes noires, elles ont le statut de documents confidentiels, protégées par FileVault et par les droits du dossier de données (SRS, SR-01 et SR-02).
5. **Licences.** N'utiliser que des dépendances compatibles avec l'EUPL-1.2. Aucun code sous AGPL (par exemple PyMuPDF). Consigner chaque nouvelle dépendance, avec sa version et sa licence, dans `docs/validation/components.md`.
6. **Langue.** Tout le projet est rédigé en anglais : code, commentaires, messages de la ligne de commande, documentation, documents de validation, noms de fichiers et de dossiers. Orthographe britannique (neutralise, pseudonymise). L'avertissement et les messages de l'installateur existent aussi en français, affichés sur un système en français (décision de Fabien du 28 décembre 2026) ; les commandes restent en anglais. Hors de cela, seul ce fichier d'instructions pour Claude est en français ; ce que Claude écrit dans le dépôt reste en anglais.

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
  cli.py            point d'entrée : propose | neutralise | check | restore | purge | new-study | window
  window.py         réponses à la fenêtre de Secretum.app (JSON) ; aucune règle dans le code Swift
  io/               lecture/écriture docx, xlsx, csv, texte (conserver mise en forme, parties masquées, métadonnées)
  detect/           denylist, allowlist, patterns (regex), presidio (+ spaCy fr et en), listes françaises (villes, hôpitaux), edspseudo (optionnel, v1.1)
  propose/          propositions de termes : document.py (règles, sans Ollama), puis Ollama (suggestions seulement)
  replace/          codes, mapping, dates (décalage par participant, v1.1)
  restore.py, check.py, report.py, auth.py (confirmation Touch ID des gestes humains), runlog.py
tests/              unit/, integration/, acceptance/ (tests indépendants), fixtures/ (un dossier par étude fictive : study99/, ortolan/, calanque/, marjolaine/)
integrations/       anythingllm/agent-skills/secretum-{propose,neutralise,check}/handler.js
                    macos/quick-actions/ (clic droit dans le Finder, créé par l'installateur)
                    macos/app/ (Secretum.app : installation et études, SwiftUI)
docs/user-guide/    documentation d'utilisation versionnée
docs/validation/    VMP.md, SRS.md, risk-assessment.md, traceability.csv, components.md, change-control.md,
                    test-protocols/, test-reports/, deviations/, reviews/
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
- Chaque risque de `docs/validation/risk-assessment.md` indique les exigences qui le maîtrisent. Les modules de priorité haute sont listés dans sa section 4.1 (seule liste de référence) et demandent la vérification renforcée du VMP (section 3.1).

## Revue et fusion (code écrit par une IA)

Claude est un outil de développement, sans pouvoir d'approbation (VMP, section 6). La procédure complète est dans `docs/validation/change-control.md`.

1. **Claude ne fusionne jamais une pull request et ne l'approuve jamais.** Seul Fabien fusionne, après une CI verte et son enregistrement de revue.
2. **Claude n'écrit jamais de commentaire commençant par `Human review:` et ne fusionne jamais.** La trace de la revue humaine est le message du commit de fusion, écrit par Fabien. Claude en prépare le brouillon à la fin de la description de chaque pull request (section « Merge commit message » du gabarit), complet : la ligne `Human review: approved` et la ligne `Reviewed:` sont déjà écrites (demande de Fabien du 31 décembre 2026) ; Claude rappelle à Fabien de corriger `Reviewed:` si elle ne dit pas ce qu'il a réellement lu ; le brouillon est retiré tant qu'une revue a un constat bloquant ouvert (décision de Fabien du 16 décembre 2026) : un message de fusion ne peut porter qu'une approbation, et la décision est le geste de fusion de Fabien ; pour refuser, il ne fusionne pas et commente `Human review: changes requested`. Après chaque intégration d'une revue (Gemini ou autre session), Claude met ce brouillon à jour et l'affiche à Fabien, prêt à copier-coller (demande de Fabien du 16 décembre 2026). Claude ne remplit jamais `docs/validation/reviews/`, ne passe jamais un document de validation au statut « Approved » et ne crée jamais d'étiquette de version (tag).
3. Chaque pull request suit `.github/pull_request_template.md` (exigences, classe de modification, risques, requalification, liste de contrôle) et ajoute une ligne sous « Unreleased » dans `CHANGELOG.md` quand elle modifie un comportement, un composant ou le dossier de validation (seule une modification de forme hors du dossier de validation en est dispensée).
4. **Revue indépendante.** Chaque pull request est relue sans le contexte de l'auteur, avant la revue humaine : soit par une autre session (par exemple avec `/code-review`), qui publie ses constats en commentaire ; soit par un relecteur externe (autre modèle, comme Gemini, ou une personne) dont Fabien transmet la revue, que l'auteur archive en commentaire intitulé « External review (<relecteur>) ». L'auteur répond à chaque constat.
5. **Tests d'acceptation indépendants.** Les tests de `tests/acceptance/` sont écrits par une session distincte, à partir de la SRS, de la vérité terrain STUDY-99 et de l'interface en ligne de commande seulement, sans lire l'implémentation. La session qui écrit l'implémentation ne les modifie pas ; si l'un d'eux échoue, elle corrige le code ou signale un écart.
6. **Vérité terrain.** Toute modification de `tests/fixtures/*/expected/` ou de `tests/fixtures/*/companion/expected/` est signalée dans la pull request ; elle demande une nouvelle revue humaine (`docs/validation/reviews/study99-ground-truth-review.md`).

## Méthode de travail (pour limiter la consommation de jetons)

- Ouvrir une pull request par lot de travail cohérent, pas une par tâche. Lancer les tests en local d'abord, puis pousser une seule fois ; ni mise à jour de branche sans conflit, ni relance inutile de la CI.
- Changer la version de la SRS, du VMP et de l'analyse de risques une seule fois par version publiée ; les pull requests suivantes complètent la même ligne d'historique.
- Proportionner les tests au changement : pour de la documentation, lancer seulement les tests concernés (traçabilité, version, composants).
- Traiter une seule tâche par session et indiquer les identifiants d'exigences de la SRS qu'elle couvre.
- Pour un lot ou une modification touchant plusieurs fichiers, commencer en mode plan (plan mode) : proposer un plan court et attendre l'accord.
- Ne lire que les fichiers nécessaires. Ne pas ouvrir en entier les gros jeux de test (fixtures) ni les journaux ; utiliser `head` ou des recherches ciblées.
- Garder une sortie de test courte (`-q`, `--tb=short`).
- Préférer de petites modifications relues. Ne pas reformater le code sans rapport avec la tâche.
- Quand une décision n'est pas couverte par la SRS, demander. Ne rien supposer sur la détection, le restore, la protection des données ou les checks.

## Périmètre de la v1.0 (mode léger)

Les propositions par Ollama (`propose`) et les actions AnythingLLM sont reportées à la v1.1 (décisions de Fabien du 31 décembre 2026). La v1.0 couvre U1 (neutraliser les documents du promoteur et les rétablir) et U4 (contrôler avant envoi). La détection repose sur la denylist, des expressions régulières (regex) et Presidio avec les modèles français et anglais de spaCy (choisis selon la langue du document). Elle n'utilise ni PyTorch, ni eds-pseudo, ni compte Hugging Face. Le décalage des dates, le module eds-pseudo et les tables de participants arrivent en v1.1. La création des études et la relecture se font dans la fenêtre de Secretum.app, avancée dans la bêta (décision de Fabien du 30 décembre 2026) ; les PDF arrivent en v1.2, et le serveur MCP en v1.3. La version en cours est la 0.1 bêta (`0.1.0b4`) ; toutes les versions à venir restent en 1.x (SRS, section 1.3, décision de Fabien du 28 décembre 2026). Ne pas intégrer en v1.0 des fonctions prévues en v1.1 ou après sans modification de la SRS.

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
