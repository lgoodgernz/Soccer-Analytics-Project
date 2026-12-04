"""Settings for the sample data generator.

Clubs, cities, stadiums and founding years are real. EVERYTHING ELSE IS
FICTIONAL: players, managers, match results and statistics are randomly
generated (see generate_data.py). 'strength' only biases the random results.
Names are plain ASCII on purpose so psql on any OS loads the file cleanly.
"""

LEAGUES = [
    {"id": 1, "name": "Premier League", "country": "England", "format": "single",
     "seasons": [("2024/25", "2024-08-17", "2025-05-25"),
                 ("2025/26", "2025-08-16", "2026-05-24")]},
    {"id": 2, "name": "La Liga", "country": "Spain", "format": "double",
     "seasons": [("2025/26", "2025-08-15", "2026-05-24")]},
]

TEAMS = [
    # Premier League
    {"name": "Arsenal",           "city": "London",              "founded": 1886, "stadium": "Emirates Stadium",          "league": 1, "strength": 1.00},
    {"name": "Manchester City",   "city": "Manchester",          "founded": 1880, "stadium": "Etihad Stadium",            "league": 1, "strength": 1.02},
    {"name": "Liverpool",         "city": "Liverpool",           "founded": 1892, "stadium": "Anfield",                   "league": 1, "strength": 0.95},
    {"name": "Chelsea",           "city": "London",              "founded": 1905, "stadium": "Stamford Bridge",           "league": 1, "strength": 0.88},
    {"name": "Tottenham Hotspur", "city": "London",              "founded": 1882, "stadium": "Tottenham Hotspur Stadium", "league": 1, "strength": 0.80},
    {"name": "Manchester United", "city": "Manchester",          "founded": 1878, "stadium": "Old Trafford",              "league": 1, "strength": 0.80},
    {"name": "Newcastle United",  "city": "Newcastle upon Tyne", "founded": 1892, "stadium": "St James' Park",            "league": 1, "strength": 0.82},
    {"name": "West Ham United",   "city": "London",              "founded": 1895, "stadium": "London Stadium",            "league": 1, "strength": 0.62},
    # La Liga
    {"name": "Real Madrid",       "city": "Madrid",              "founded": 1902, "stadium": "Santiago Bernabeu",         "league": 2, "strength": 1.00},
    {"name": "FC Barcelona",      "city": "Barcelona",           "founded": 1899, "stadium": "Camp Nou",                  "league": 2, "strength": 0.98},
    {"name": "Atletico Madrid",   "city": "Madrid",              "founded": 1903, "stadium": "Metropolitano Stadium",     "league": 2, "strength": 0.90},
    {"name": "Sevilla",           "city": "Sevilla",             "founded": 1890, "stadium": "Ramon Sanchez-Pizjuan",     "league": 2, "strength": 0.65},
]

# Fictional name pools: nationality -> (first names, last names)
NAMES = {
    "England":     (["Jack","Harry","Oliver","George","Charlie","Tom","Ben","Sam","Luke","Callum"],
                    ["Walker","Hughes","Bennett","Fletcher","Harrison","Cooper","Mills","Palmer","Dawson","Hartley"]),
    "Spain":       (["Pablo","Sergio","Diego","Alvaro","Javier","Hugo","Marcos","Adrian","Ivan","Raul"],
                    ["Navarro","Castillo","Ortega","Molina","Vidal","Serrano","Campos","Herrera","Paredes","Lozano"]),
    "France":      (["Lucas","Theo","Antoine","Maxime","Julien","Remi","Nolan","Baptiste","Mathis","Yann"],
                    ["Moreau","Lefebvre","Girard","Fontaine","Chevalier","Marchand","Dupuis","Renard","Colin","Garnier"]),
    "Brazil":      (["Rafael","Thiago","Gustavo","Matheus","Felipe","Caio","Bruno","Vinicius","Leandro","Danilo"],
                    ["Silva","Oliveira","Santos","Costa","Ribeiro","Almeida","Barbosa","Teixeira","Moura","Cardoso"]),
    "Germany":     (["Jonas","Lukas","Felix","Moritz","Leon","Tim","Niklas","Florian","Jannik","Kai"],
                    ["Becker","Hoffmann","Schulz","Wagner","Koch","Richter","Brandt","Keller","Vogel","Lange"]),
    "Italy":       (["Marco","Luca","Matteo","Andrea","Federico","Davide","Simone","Nicolo","Giorgio","Stefano"],
                    ["Rossi","Ferrari","Conti","Bellini","Moretti","Greco","Rinaldi","Barbieri","Fabbri","Caruso"]),
    "Portugal":    (["Tiago","Rui","Nuno","Goncalo","Diogo","Joao","Pedro","Ricardo","Andre","Miguel"],
                    ["Ferreira","Pereira","Carvalho","Nunes","Pinto","Correia","Monteiro","Matos","Faria","Lopes"]),
    "Netherlands": (["Daan","Sven","Joris","Bram","Niels","Thijs","Ruben","Jesse","Milan","Stijn"],
                    ["de Vries","Jansen","Bakker","Visser","Smit","Meijer","Mulder","Brouwer","Dekker","Hendriks"]),
    "Argentina":   (["Matias","Nicolas","Facundo","Lautaro","Santiago","Franco","Emiliano","Tomas","Agustin","Joaquin"],
                    ["Acosta","Benitez","Dominguez","Figueroa","Gimenez","Iglesias","Maldonado","Quiroga","Sosa","Villalba"]),
    "Nigeria":     (["Chidi","Emeka","Tunde","Kelechi","Femi","Obinna","Segun","Ikenna","Dayo","Ade"],
                    ["Okafor","Adeyemi","Balogun","Eze","Nwosu","Oladipo","Abubakar","Ogunleye","Chukwu","Bello"]),
}
