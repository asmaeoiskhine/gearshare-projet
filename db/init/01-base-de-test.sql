-- Exécuté par l'image postgres au PREMIER démarrage seulement (volume vide).
-- Crée la base utilisée par pytest, à côté de la base de développement.
CREATE DATABASE gearshare_test;
