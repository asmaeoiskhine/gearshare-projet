# Plan d'implémentation — Rechercher et trier les annonces

**Fiche** : [fiche.md](fiche.md)
**Statut** : validé

## 1. Rappel du périmètre

- User stories couvertes par ce plan : US-01, US-02 et US-03 (40 critères).
- Hors plan : toute la section 5 de la fiche, notamment les filtres, les accents, la pertinence et les statistiques de recherche.
- La branche n'est fusionnée qu'une fois complète. Entre les étapes 1 et 3, l'API sait chercher et trier, mais la page ne le propose pas encore.

## 2. Décisions retenues

### 2.1. Reprises de la fiche (section 7)

- Chaque mot est exigé, dans le titre ou la description, sans tenir compte des majuscules. `%` et `_` sont des caractères ordinaires.
- Les objets indisponibles sont montrés, toujours après les disponibles.
- Par défaut, les plus récents d'abord. Trois tris : prix croissant, prix décroissant, meilleure note.
- L'API refuse un tri inconnu. La page revient à l'ordre par défaut.
- Changer de recherche ou de tri ramène à la première page.

### 2.2. API : `GET /items`

| Paramètre | Règle |
|---|---|
| `q` | Espaces autour retirés, puis 120 caractères au plus, sinon 422. Vide : toutes les annonces |
| `tri` (nouveau) | `prix_croissant`, `prix_decroissant` ou `meilleure_note`, sinon 422. Absent : les plus récentes |
| `disponible`, `skip`, `limit` | Inchangés |

- La réponse reste une simple liste, avec les mêmes champs.
- `Tri` est un `Literal` dans `backend/app/schemas/item.py`, comme `StatutAffiche` dans `schemas/reservation.py`.
- **À signaler dans la PR** : l'ordre par défaut et le sens de `q` changent pour tous les clients de l'API.

### 2.3. Savoir s'il reste des résultats

**Choix : la page demande 21 annonces et en affiche 20.** La 21e prouve qu'il existe une page suivante.

| Option | Effet sur le contrat | Verdict |
|---|---|---|
| **Demander 21 annonces** | Aucun : `limit` accepte déjà jusqu'à 100 | **Retenue** : aucune requête en plus |
| En-tête avec le total | Compatible, mais un `COUNT` à chaque page et `_send` à modifier, car il ne renvoie que le corps | Écartée : la fiche ne demande aucun total |
| Objet `{items, total}` | Casse tous les clients et une dizaine de tests | Écartée |

`skip` vaut `(page - 1) * 20`, et non un multiple de 21.

### 2.4. Recherche et tri dans le backend

- **Découpage** : `ItemService.lister` découpe `q` en mots avec `split()`. `ItemRepository.list_all` reçoit `mots` et `tri`. C'est son seul appelant.
- **Comparaison** : pour chaque mot, `or_(Item.titre.icontains(mot, autoescape=True), Item.description.icontains(mot, autoescape=True))`. Les valeurs restent paramétrées. Une description vide (`NULL`) n'empêche pas de trouver le titre.
- **Ordres**, dans une liste fermée du repository. Aucun texte reçu n'entre dans le SQL :

| Tri | Ordre complet |
|---|---|
| Par défaut | disponibles, `created_at` ↓, `id` ↓ |
| `prix_croissant` | disponibles, prix ↑, note ↓ (sans avis à la fin), `created_at` ↓, `id` ↓ |
| `prix_decroissant` | disponibles, prix ↓, note ↓ (sans avis à la fin), `created_at` ↓, `id` ↓ |
| `meilleure_note` | disponibles, note ↓ (sans avis à la fin), nombre d'avis ↓, prix ↑, `created_at` ↓, `id` ↓ |

- **`nulls_last()` est obligatoire** : en ordre décroissant, PostgreSQL place les `NULL` en premier.
- **`id` ↓ est le dernier critère** : il est unique. Sans lui, deux objets de même date pourraient changer de place entre deux pages.
- `Item.note_moyenne` est déjà arrondie à une décimale : l'ordre suit la note affichée.
- `selectinload(Item.owner)` reste : toujours 2 requêtes SQL.

### 2.5. Frontend

- **Adresse** : `/items?q=vélo&tri=prix_croissant&page=2`. Les valeurs vides et la page 1 n'y figurent pas.
- **Un seul formulaire GET**, avec le champ, la liste des tris et un bouton « Afficher ». La recherche et le tri partent toujours ensemble, sans numéro de page : AC-02.12 et AC-03.8 en découlent. Sans JavaScript, choisir un tri demande donc un clic sur le bouton.
- **Pas de `maxlength` sur le champ** : le navigateur couperait la saisie en silence, et le message d'AC-01.10 n'apparaîtrait jamais.
- **Paramètres lus comme du texte** (`q`, `tri`, `page`). Avec `page: int`, FastAPI répondrait 422 à « abc ».
- **Numéro de page** : seulement des chiffres `0-9`, sinon page 1. Il est plafonné à `PAGE_MAX = 1_000_000` **avant** la conversion. Python refuse en effet de convertir un texte de plus de 4 300 chiffres, et PostgreSQL refuse un `OFFSET` trop grand.
- **`list_items` n'envoie pas les valeurs vides** : `httpx` transformerait `None` en `tri=`, que l'API refuserait.
- **Recherche trop longue** : le backend décide (422). La page affiche « Votre recherche est trop longue : 120 caractères au maximum. » avec le code 422, comme `create_item`. `ApiError.messages()` donnerait un texte anglais. La page n'envoie que des valeurs valides pour les autres paramètres, donc un 422 vient toujours de `q`.
- **États de la page**, testés dans cet ordre :

| Cas | Affichage | Code |
|---|---|---|
| Recherche trop longue | Message et saisie conservée, aucune annonce | 422 |
| Des annonces | La grille et les liens utiles | 200 |
| Aucune annonce, page > 1 | « Cette page n'existe pas. », lien vers la première page | 200 |
| Aucune annonce, avec une recherche | « Aucun résultat pour « … » », lien vers `/items` | 200 |
| Aucune annonce, sans recherche | « Le catalogue commence ici », inchangé | 200 |

- Les liens sont construits avec `urlencode` dans le router. Jinja échappe la saisie réaffichée.
- Aucun JavaScript, aucune dépendance et aucun `|safe`.

### 2.6. Décisions prises par l'équipe à la relecture du plan

| # | Question | Décision | Étape |
|---|---|---|---|
| D1 | Un numéro de page énorme est-il « invalide » (AC-03.6) ou « au-delà de la dernière page » (AC-03.7) ? | **Au-delà** : c'est un vrai numéro. Le message d'AC-03.7 s'affiche | 6 |
| D2 | Que montrer en page 2 d'une recherche sans aucun résultat ? | « Cette page n'existe pas. » Le lien mène à la page 1, qui affiche « Aucun résultat » | 6 |
| D3 | Les espaces autour de la recherche comptent-ils dans les 120 caractères ? | **Non**. Sinon, 121 espaces seraient refusés, contre AC-01.8 | 2 |
| D4 | À prix et note égaux, le nombre d'avis départage-t-il ? | **Non** : la section 7 passe directement à la plus récente. AC-02.17 ne tranche pas, car les nombres d'avis y sont égaux | 3 |
| D5 | L'exemple d'AC-02.5 était impossible : avec 2 et 10 avis affichés à 4,5, les deux moyennes valent exactement 4,5 | La fiche est corrigée : **11 avis** au lieu de 10 (49/11 = 4,4545…, affiché 4,5), ce qui prouve « même si sa moyenne est plus basse » | 3 |
| D6 | Le lien « première page » d'AC-03.7 garde-t-il la recherche et le tri ? | **Oui**, comme « précédent » et « suivant » | 6 |
| D7 | Que faire du caractère nul (`%00`) dans `q` ? PostgreSQL ne l'accepte pas | Le traiter comme un espace. Ailleurs, le projet le refuse (422), mais ici rien n'est enregistré, et la page afficherait à tort « trop longue » | 2 |
| D8 | Métrique : les objets indisponibles comptent-ils parmi les « objets proposés » ? | **Oui**, car la liste les montre. La base ne garde pas l'ancienne disponibilité | Recette |

**Défaut existant, laissé de côté** : `skip` n'a pas de maximum dans l'API. Une valeur énorme donne sans doute une erreur 500. La page ne l'enverra jamais ; à traiter à part.

### 2.7. Tests existants concernés

| Test | Effet |
|---|---|
| `test_items.py` : `test_lister_avec_skip_saute_les_premiers` | **À adapter, étape 1** : 50 objets de même date, donc `Item 10` à `Item 1` |
| `test_feature_supprimer_compte.py` : `test_ac_03_1_les_objets_d_un_preteur_parti_quittent_la_liste` (6 cas) | **À adapter, étape 1** : `[reste.id, item_velo.id]` avant le départ d'Alice |
| `test_feature_supprimer_compte.py` : `test_la_pagination_ne_compte_pas_les_objets_retires` | **À adapter, étape 1** : même découpage, ordre inverse |
| `test_items.py` : `test_lister_filtre_par_titre_sans_tenir_compte_de_la_casse` | Reste vert à l'étape 2 : la description de la perceuse ne contient pas « ville » |
| `test_items.py` : autres tests de liste | Restent verts : un seul objet attendu, ou un 422 |
| `test_feature_avis.py` : `test_ac_03_1_...` et `test_ac_03_3_...`, qui lisent `[0]` | Restent verts : un seul objet |
| `test_feature_avis.py` : `test_la_liste_avec_reputation_reste_a_deux_requetes_sql` | Doit rester à 2 requêtes |
| `test_feature_mon_compte.py` (`[annonce] = ...`), `test_autorisations.py`, `test_feature_mes_reservations.py`, et `test_ac_01_4_...` de `test_feature_supprimer_compte.py` | Restent verts : un seul objet, ou aucun contrôle d'ordre |
| Frontend, `test_mes_reservations.py` : `test_ac_01_1_le_menu_mene_aux_deux_pages` et `test_ac_01_2_le_lien_est_absent_pour_un_visiteur` | Restent verts : seuls tests à ouvrir `/items`, avec une liste vide. Ils ne vérifient que le menu |

**Aucun test frontend existant n'est à adapter.**

## 3. Étapes

Les tests vont dans `backend/tests/test_feature_recherche_tri.py` (B) et `frontend/tests/test_recherche_tri.py` (F). Les commandes ciblent le **fichier**, car d'autres features ont aussi des `test_ac_01_...`.

**Règles pour les tests backend** :

- `created_at` vaut `now()` de la transaction : tous les objets d'un test ont la même date. Un test sur la date la fixe donc **explicitement**.
- Les objets sont créés dans un ordre différent du résultat attendu et de son inverse.
- L'aide `noter(db, item, emprunteur, *notes)` crée un prêt `terminee` et un avis par note. Les mêmes dates peuvent resservir : `ex_reservations_item_creneau` ignore ce statut.
- `marquer_supprime` et `nouvel_item` s'importent de `tests.test_feature_supprimer_compte`, comme le fait `test_suppression_concurrence.py`. `nouvel_item` fixe le prix à 5 € : modifier ensuite `tarif_jour`, ou écrire une aide locale.

### Étape 1 — Prérequis : un ordre par défaut stable

- **Objectif** : les disponibles d'abord, puis les plus récents, sans égalité possible.
- **Fichiers touchés** :
  - `backend/app/repositories/item.py`
  - `backend/tests/test_feature_recherche_tri.py` (nouveau)
  - `backend/tests/test_items.py`, `backend/tests/test_feature_supprimer_compte.py`
- **Changements** :
  - `list_all` trie par `disponible` ↓, `created_at` ↓, `id` ↓ ;
  - les trois tests de la section 2.7 sont adaptés.
- **Tests à écrire** :
  - `test_ac_02_10_le_plus_recent_d_abord_par_defaut` : le plus récent est créé en premier, donc avec le plus petit `id`
  - `test_ac_02_15_un_objet_disponible_passe_avant_un_indisponible_plus_recent`
  - `test_ac_03_1_et_03_2_vingt_et_un_objets_sur_deux_pages` : `limit=21` donne 21 objets, puis `skip=20` donne le dernier
- **Critères d'acceptation couverts** : AC-02.10, AC-02.15 ; côté backend pour AC-03.1 et AC-03.2
- **Vérification** :

  ```bash
  docker compose run --rm backend pytest tests/test_feature_recherche_tri.py tests/test_items.py
  docker compose run --rm backend pytest tests/test_feature_supprimer_compte.py -k "ac_03_1 or pagination"
  docker compose run --rm backend pytest
  ```

### Étape 2 — API : la recherche par mots

- **Objectif** : `q` trouve les objets qui contiennent tous les mots, dans le titre ou la description.
- **Fichiers touchés** :
  - `backend/app/repositories/item.py`, `backend/app/services/item.py`, `backend/app/routers/items.py`
  - `backend/tests/test_feature_recherche_tri.py`
- **Changements** :
  - `list_all` reçoit `mots` à la place de `q` (section 2.4) ;
  - `lister` remplace le caractère nul par un espace, puis découpe (D7) ;
  - le router déclare `q` avec `StringConstraints(strip_whitespace=True, max_length=120)`, comme `EstablishmentUpdate`.
- **Tests à écrire** :
  - les tests (B) d'AC-01.1 à AC-01.8 et d'AC-01.10 à AC-01.15 (noms en section 4)
  - `test_ac_01_9_une_recherche_sans_resultat_renvoie_une_liste_vide`
  - `test_les_caracteres_d_echappement_sont_ordinaires` : `/` et `\` ne trouvent que les titres qui les contiennent
  - `test_un_caractere_nul_ne_provoque_pas_d_erreur`
  - `test_les_espaces_autour_ne_comptent_pas_dans_la_limite` (D3)
  - `test_la_recherche_se_combine_avec_disponible`
- **Critères d'acceptation couverts** : AC-01.1 à AC-01.8, AC-01.11, AC-01.13, AC-01.14 ; côté backend pour AC-01.9, AC-01.10, AC-01.12 et AC-01.15
- **Vérification** :

  ```bash
  docker compose run --rm backend pytest tests/test_feature_recherche_tri.py
  docker compose run --rm backend pytest
  ```

### Étape 3 — API : les trois tris

- **Objectif** : `GET /items?tri=...` trie par prix ou par note, avec toutes les règles d'égalité.
- **Fichiers touchés** :
  - `backend/app/schemas/item.py` (`Tri`), `backend/app/repositories/item.py`
  - `backend/app/services/item.py`, `backend/app/routers/items.py`
  - `backend/tests/test_feature_recherche_tri.py`
- **Changements** : les ordres de la section 2.4 et le paramètre `tri`, transmis du router au repository.
- **Tests à écrire** :
  - les tests (B) d'AC-02.1 à AC-02.9, AC-02.11, AC-02.12, AC-02.14, AC-02.16 et AC-02.17 (noms en section 4)
  - `test_ac_03_5_chaque_objet_est_vu_une_fois_et_une_seule` : 45 objets identiques et de même date, pour l'ordre par défaut et chaque tri. Les pages mises bout à bout donnent **exactement** les `id` décroissants
  - `test_le_nombre_d_avis_ne_departage_pas_le_tri_par_prix` (D4)
  - `test_la_liste_triee_et_recherchee_reste_a_deux_requetes_sql` : pour chaque tri
  - Le test d'AC-01.12 est étendu aux trois tris
- **Critères d'acceptation couverts** : AC-02.1 à AC-02.9, AC-02.14, AC-02.16, AC-02.17, AC-03.5 ; côté backend pour AC-02.11 et AC-02.12
- **Vérification** :

  ```bash
  docker compose run --rm backend pytest tests/test_feature_recherche_tri.py -k "ac_02 or ac_03 or requetes"
  docker compose run --rm backend pytest
  ```

  Puis retirer `id` de l'ordre, sans commit : `test_ac_03_5_...` doit échouer. Le remettre.

### Étape 4 — Frontend : le champ de recherche

- **Objectif** : on cherche depuis la page, et chaque cas sans annonce a son propre message.
- **Fichiers touchés** :
  - `frontend/app/api_client.py` (`list_items`), `frontend/app/routers/items.py`
  - `frontend/app/templates/items/list.html`
  - `frontend/app/static/style.css`, `frontend/app/templates/base.html` (version du CSS)
  - `frontend/tests/test_recherche_tri.py` (nouveau)
- **Changements** :
  - `list_items(*, q=None, limit=20)`, sans envoyer les valeurs vides ;
  - formulaire GET vers `/items`, avec un `<label>` et un champ `type="search"` prérempli ;
  - messages « Aucun résultat » et « trop longue ». Une autre erreur que le 422 suit le gestionnaire global.
- **Tests à écrire** :
  - les tests (F) d'AC-01.1, AC-01.8, AC-01.9, AC-01.10, AC-01.12 et AC-01.15 (noms en section 4)
  - `test_la_saisie_reaffichee_est_echappee` : `"><script>`, dans le champ et dans le message
  - `test_le_catalogue_vide_garde_son_message`
  - `test_un_backend_indisponible_reste_une_page_d_erreur` : 503
- **Critères d'acceptation couverts** : AC-01.9, AC-01.10, AC-01.12, AC-01.15 ; affichage d'AC-01.1 et AC-01.8
- **Vérification** :

  ```bash
  docker compose run --rm --no-deps frontend pytest tests/test_recherche_tri.py
  docker compose run --rm --no-deps frontend pytest
  ```

### Étape 5 — Frontend : le choix du tri

- **Objectif** : on trie depuis la page, avec ou sans recherche.
- **Fichiers touchés** :
  - `frontend/app/api_client.py`, `frontend/app/routers/items.py`
  - `frontend/app/templates/items/list.html`
  - `frontend/app/static/style.css` (`select`, sans style aujourd'hui), `frontend/app/templates/base.html` (version du CSS)
  - `frontend/tests/test_recherche_tri.py`
- **Changements** :
  - `TRIS` associe chaque valeur à son libellé. Un tri absent de `TRIS` n'est pas envoyé ;
  - `<select name="tri">` dans le même formulaire. « Les plus récentes » a une valeur vide ;
  - le tri choisi reste sélectionné, même avec une recherche trop longue.
- **Tests à écrire** :
  - les tests (F) d'AC-02.11, AC-02.12 et AC-02.13 (noms en section 4)
  - `test_chaque_tri_est_propose_et_transmis`
- **Critères d'acceptation couverts** : AC-02.11, AC-02.12, AC-02.13
- **Vérification** :

  ```bash
  docker compose run --rm --no-deps frontend pytest tests/test_recherche_tri.py -k "ac_02 or tri_est_propose"
  docker compose run --rm --no-deps frontend pytest
  ```

### Étape 6 — Frontend : parcourir toutes les pages

- **Objectif** : toutes les annonces sont accessibles, sans perdre la recherche ni le tri.
- **Fichiers touchés** :
  - `frontend/app/api_client.py` (`skip`), `frontend/app/routers/items.py`
  - `frontend/app/templates/items/list.html`
  - `frontend/app/static/style.css`, `frontend/app/templates/base.html` (version du CSS)
  - `frontend/tests/test_recherche_tri.py`
- **Changements** :
  - une fonction lit le numéro de page et une autre construit les adresses (section 2.5) ;
  - la page demande 21 annonces et en affiche 20 ;
  - `<nav aria-label="Pages de résultats">`, présent seulement s'il contient un lien ;
  - message « Cette page n'existe pas. ».
- **Tests à écrire** :
  - les tests (F) d'AC-03.1 à AC-03.4 et d'AC-03.6 à AC-03.8 (noms en section 4)
  - `test_un_numero_de_page_enorme_affiche_page_inexistante` : `999999999999` et 5 000 chiffres. Le `skip` envoyé reste borné (D1)
  - `test_page_2_d_une_recherche_sans_resultat` (D2)
- **Critères d'acceptation couverts** : AC-03.1 à AC-03.4, AC-03.6 à AC-03.8
- **Vérification** :

  ```bash
  docker compose run --rm --no-deps frontend pytest
  docker compose run --rm backend pytest
  ```

  Puis la recette (section 6).

## 4. Traçabilité critères → tests

(B) : `backend/tests/test_feature_recherche_tri.py`. (F) : `frontend/tests/test_recherche_tri.py`.

| Critère | Test | Étape |
|---|---|---|
| AC-01.1 | (B) `test_ac_01_1_la_recherche_ne_montre_que_les_objets_qui_correspondent` ; (F) `test_ac_01_1_le_champ_transmet_la_recherche` | 2, 4 |
| AC-01.2 | (B) `test_ac_01_2_un_mot_de_la_description_suffit` | 2 |
| AC-01.3 | (B) `test_ac_01_3_tous_les_mots_sont_exiges_dans_n_importe_quel_ordre` (et un mot dans le titre, l'autre dans la description) | 2 |
| AC-01.4 | (B) `test_ac_01_4_les_majuscules_ne_comptent_pas` (« VILLE » et « VÉLO ») | 2 |
| AC-01.5 | (B) `test_ac_01_5_une_partie_de_mot_suffit` | 2 |
| AC-01.6 | (B) `test_ac_01_6_le_pourcent_est_un_caractere_ordinaire` | 2 |
| AC-01.7 | (B) `test_ac_01_7_le_tiret_bas_est_un_caractere_ordinaire` | 2 |
| AC-01.8 | (B) `test_ac_01_8_une_recherche_vide_renvoie_tout` (vide, espaces, 121 espaces) ; (F) `test_ac_01_8_une_recherche_vide_affiche_tout_sans_erreur` | 2, 4 |
| AC-01.9 | (B) `test_ac_01_9_une_recherche_sans_resultat_renvoie_une_liste_vide` ; (F) `test_ac_01_9_message_sans_resultat_et_lien_vers_tout` | 2, 4 |
| AC-01.10 | (B) `test_ac_01_10_plus_de_120_caracteres_est_refuse` ; (F) `test_ac_01_10_message_avec_la_limite_et_saisie_conservee` | 2, 4 |
| AC-01.11 | (B) `test_ac_01_11_120_caracteres_ou_un_seul_sont_acceptes` | 2 |
| AC-01.12 | (B) `test_ac_01_12_meme_liste_pour_un_visiteur_et_un_etudiant` ; (F) `test_ac_01_12_meme_page_pour_un_visiteur_et_un_connecte` | 2, 3, 4 |
| AC-01.13 | (B) `test_ac_01_13_mes_propres_objets_figurent_dans_les_resultats` | 2 |
| AC-01.14 | (B) `test_ac_01_14_un_objet_retire_n_est_pas_trouve` | 2 |
| AC-01.15 | (B) `test_ac_01_15_un_objet_indisponible_est_trouve` ; (F) `test_ac_01_15_un_objet_indisponible_est_signale` | 2, 4 |
| AC-02.1 | (B) `test_ac_02_1_prix_croissant` | 3 |
| AC-02.2 | (B) `test_ac_02_2_prix_decroissant` | 3 |
| AC-02.3 | (B) `test_ac_02_3_meilleure_note` | 3 |
| AC-02.4 | (B) `test_ac_02_4_sans_avis_apres_la_plus_mauvaise_note` | 3 |
| AC-02.5 | (B) `test_ac_02_5_a_note_affichee_egale_le_plus_d_avis_d_abord` (2 avis et 11 avis : D5) | 3 |
| AC-02.6 | (B) `test_ac_02_6_a_note_et_avis_egaux_le_moins_cher_d_abord` | 3 |
| AC-02.7 | (B) `test_ac_02_7_a_prix_egal_la_meilleure_note_d_abord` (deux tris) | 3 |
| AC-02.8 | (B) `test_ac_02_8_un_indisponible_moins_cher_vient_a_la_fin` | 3 |
| AC-02.9 | (B) `test_ac_02_9_les_disponibles_d_abord_et_chaque_groupe_trie` (trois tris) | 3 |
| AC-02.10 | (B) `test_ac_02_10_le_plus_recent_d_abord_par_defaut` | 1 |
| AC-02.11 | (B) `test_ac_02_11_trier_sans_recherche_renvoie_tout` ; (F) `test_ac_02_11_trier_sans_recherche` | 3, 5 |
| AC-02.12 | (B) `test_ac_02_12_trier_garde_les_seuls_resultats` ; (F) `test_ac_02_12_le_formulaire_garde_la_recherche_et_le_tri` | 3, 5 |
| AC-02.13 | (F) `test_ac_02_13_un_tri_inconnu_affiche_l_ordre_par_defaut` | 5 |
| AC-02.14 | (B) `test_ac_02_14_l_api_refuse_un_tri_inconnu` (422, y compris `tri=` vide) | 3 |
| AC-02.15 | (B) `test_ac_02_15_un_objet_disponible_passe_avant_un_indisponible_plus_recent` | 1 |
| AC-02.16 | (B) `test_ac_02_16_a_prix_egal_sans_avis_apres_un_objet_note` (deux tris) | 3 |
| AC-02.17 | (B) `test_ac_02_17_a_egalite_complete_le_plus_recent_d_abord` (trois tris ; le plus récent a le plus petit `id`) | 3 |
| AC-03.1 | (B) `test_ac_03_1_et_03_2_vingt_et_un_objets_sur_deux_pages` ; (F) `test_ac_03_1_vingt_annonces_et_un_lien_suivant` | 1, 6 |
| AC-03.2 | (B) même test que pour AC-03.1 ; (F) `test_ac_03_2_la_deuxieme_page_a_seulement_un_lien_precedent` | 1, 6 |
| AC-03.3 | (F) `test_ac_03_3_aucun_lien_jusqu_a_vingt_annonces` | 6 |
| AC-03.4 | (F) `test_ac_03_4_suivant_puis_precedent_gardent_la_recherche_et_le_tri` (avec « vélo & co ») | 6 |
| AC-03.5 | (B) `test_ac_03_5_chaque_objet_est_vu_une_fois_et_une_seule` | 3 |
| AC-03.6 | (F) `test_ac_03_6_un_numero_invalide_affiche_la_premiere_page` (`0`, `-1`, `abc`, `1.5`, vide) | 6 |
| AC-03.7 | (F) `test_ac_03_7_une_page_au_dela_de_la_derniere` | 6 |
| AC-03.8 | (F) `test_ac_03_8_le_formulaire_ramene_a_la_premiere_page` (aucun champ `page`) | 6 |

## 5. Migration et retour arrière

- **Aucune migration** : aucune table, colonne ou contrainte n'est ajoutée, et aucune donnée n'est modifiée. Il n'y a donc pas de `downgrade()` à écrire.
- **Mise en service** : le backend d'abord, puis le frontend. L'ancien backend ignorerait `tri` sans erreur.
- **Annuler la feature** : revenir à l'ancien frontend, puis à l'ancien backend. Les adresses enregistrées avec `?q=...` restent valides : l'ancienne page ignore ces paramètres.
- L'ordre par défaut redeviendrait alors du plus ancien au plus récent.

## 6. Recette manuelle

**Avant la mise en service**, noter la métrique sur les 30 derniers jours, puis la relancer 30 jours après :

```bash
docker compose exec db psql -U gearshare -d gearshare -c "SELECT round(100.0 * count(*) FILTER (WHERE EXISTS (SELECT 1 FROM reservations r WHERE r.item_id = i.id AND r.date_debut >= current_date - 30 AND r.date_debut < current_date)) / nullif(count(*), 0), 1) AS pct_objets_demandes FROM items i JOIN users u ON u.id = i.owner_id WHERE u.deleted_at IS NULL AND i.created_at < current_date"
```

Ajouter 25 objets d'essai au premier compte actif :

```bash
docker compose exec db psql -U gearshare -d gearshare -c "INSERT INTO items (owner_id, titre, description, tarif_jour, disponible) SELECT (SELECT id FROM users WHERE deleted_at IS NULL ORDER BY id LIMIT 1), 'Essai tri ' || n, 'camping', 5 + n % 3, n % 6 <> 0 FROM generate_series(1, 25) AS n"
```

1. Ouvrir `/items` sans être connecté : 20 annonces, « Suivant » mais pas « Précédent ».
2. Aller jusqu'à la dernière page : les indisponibles sont à la fin, et « Suivant » disparaît.
3. Chercher « camping » : les objets d'essai apparaissent, alors que le mot n'est pas dans leur titre.
4. Trier par prix croissant : la recherche reste. Faire « Suivant », puis « Précédent » : tout est conservé.
5. En page 2, changer de tri : retour à la première page.
6. Trier par meilleure note : les objets sans avis viennent après les objets notés.
7. Chercher « trottinette » : message sans résultat, et le lien ramène à toutes les annonces.
8. Chercher « % », puis uniquement des espaces : aucune erreur.
9. Coller un texte de 121 caractères : message avec la limite, saisie conservée, aucune annonce.
10. Modifier l'adresse : `?tri=xyz`, `?page=abc` et `?page=0` affichent la première page. `?page=999` indique que la page n'existe pas.
11. Se connecter et refaire l'étape 4 : même liste, dans le même ordre.
12. Vérifier la page au clavier et sur un écran étroit.

Supprimer les objets d'essai :

```bash
docker compose exec db psql -U gearshare -d gearshare -c "DELETE FROM items WHERE titre LIKE 'Essai tri %'"
```

### Résultat de la recette

Faite dans le navigateur par Asmae le 2026-12-20. Les 11 vérifications sont OK :

- pages « précédent » et « suivant » ;
- objets indisponibles à la fin ;
- recherche dans la description ;
- tri conservé entre les pages ;
- retour à la première page ;
- objets sans avis à la fin ;
- message sans résultat ;
- « % » et espaces ;
- adresses invalides ;
- contour au clavier sur la liste des tris ;
- écran étroit.

**Métrique « avant »** : 0 % sur la base de développement le 2026-12-20, un chiffre sans valeur réelle
car il ne reflète pas l'usage de GearShare.

## 7. Corrections après relecture

Relecture de toute la branche par l'agent relecteur : aucune faille de sécurité et aucun défaut
bloquant. Six points ont été corrigés.

| # | Défaut trouvé | Correction |
|---|---|---|
| 1 | Une recherche démesurée (environ 50 000 caractères dans l'adresse) donnait une erreur 500 : `httpx` refuse l'adresse avec `InvalidURL`, que `api_client.py` n'attrapait pas | L'erreur devient un 422, et la page affiche « trop longue » avec la saisie conservée. Test : `test_une_recherche_demesuree_affiche_le_meme_message` |
| 2 | L'échappement de `%`, `_`, `/` et `\` n'était testé que dans le titre | Descriptions ajoutées aux tests, et `test_les_caracteres_speciaux_sont_ordinaires_dans_la_description` |
| 3 | Les majuscules n'étaient testées que dans le titre | `test_ac_01_4_les_majuscules_ne_comptent_pas_dans_la_description` |
| 4 | Le badge « Disponible », l'option « Les plus récentes » et le libellé du champ n'étaient pas vérifiés | Vérifications ajoutées aux tests (F) d'AC-01.15, AC-02.13 et AC-01.1 |
| 5 | Le lien « Revenir à la première page » n'était pas testé avec des caractères spéciaux | `test_page_2_d_une_recherche_sans_resultat` utilise « vélo & co » |
| 6 | Le contour au clavier de la liste des tris était annulé par une règle CSS placée plus bas | La règle ne concerne plus `select` |

- **Preuves** : le test du point 1 échouait avant la correction. Pour les points 2 à 5, chaque
  protection a été retirée sur une copie du code, et les tests renforcés ont échoué.
- **Le point 6 n'a pas de test** : il se vérifie au clavier pendant la recette (point 12).
- **Limite restante** : au-delà d'environ 65 000 caractères dans l'adresse, le serveur répond lui-même
  par une erreur 400, avant d'atteindre la page.

**À traiter à part** : le contour au clavier des autres champs (`input` et `textarea`) est annulé de la
même façon. Ce défaut est déjà présent sur `main` et n'est pas corrigé ici.
