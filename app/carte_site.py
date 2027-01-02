# Projet 2027 - la carte du restaurant et la soiree etape sur le site de La Rocade (Ivo, 01/01/2027).
# La carte est lue EN DIRECT dans le menu du Coeur (/data/restaurant/menu.json) : un prix change dans la gestion change aussi ici.
# Un produit desactive ou supprime dans la gestion n'apparait pas. Traductions : TERMES (es, en) ; un texte nouveau sans traduction reste en francais (compte dans ETAT).
import html, re, urllib.parse
from datetime import datetime
from zoneinfo import ZoneInfo
MAIL = "hotelrocade@gmx.fr"
PRIX_ETAPE = (104.90, 144.90)   # 1 et 2 personnes, a partir du 01/01/2027 (meme regle que les factures)
ORDRE = ["Entrées", "Salades", "Plat du jour", "Nos viandes", "Nos pâtes", "Nos pizzas", "Les suppléments", "Desserts"]
SUPPLEMENT_ETAPE = {73: 7.0}   # Chateaubriand 360 g (double viande) : + 7 EUR en soiree etape, seul supplement de la carte (Ivo, 02/01/2027)
VEDETTES = [76, 71, 87, 104]    # plats montres sur la page d'accueil (numeros de la carte) ; s'il en manque un, il est saute
def e(x): return html.escape(str(x), quote=True)
def prix(x, l): return f"€{x:.2f}" if l == "en" else f"{x:.2f} €".replace(".", ",")

def taille(s, l): s = re.sub(r"(?<=\d)(?=[a-z])", " ", s); return s if l == "en" else s.replace(".", ",")

T = {
"fr": dict(nav="Restaurant", titre="Restaurant La Rocade à Pamiers : la carte et les prix", desc="La carte du restaurant de l'Hôtel La Rocade à Pamiers : pizzas, viandes, pâtes, salades et desserts. Le soir du lundi au samedi, sur réservation.",
 h1="La carte du restaurant", intro="Le soir, du lundi au samedi, en salle ou sur la terrasse couverte.", table="Réserver une table", voir="Voir toute la carte",
 heures=[("Ouvert", "du lundi au samedi, à partir de 19 h"), ("Dernière commande", "21 h"), ("Réservation", "par téléphone, au {t}"), ("Fermé", "le dimanche")],
 soir="Ce soir : ouvert à partir de 19 h, sur réservation", encours="Ouvert ce soir : commandes jusqu'à 21 h", fini="Commandes terminées pour ce soir", dim="Fermé aujourd'hui, comme tous les dimanches",
 pub="Ce soir, on dîne à La Rocade", pubp="{n} pizzas, des viandes, des pâtes et des desserts. Regardez la carte et les prix avant de venir.", pubp2="Regardez la carte et les prix avant de venir.",
 eh="Soirée étape pour les sociétés", ep="La nuit, le dîner et le petit-déjeuner pour un seul prix. Vos salariés choisissent leur dîner librement, dans toute la carte du restaurant.",
 f1=("Trois plats", "Entrée, plat et dessert au choix dans la carte.", "Boisson en plus"), f2=("Deux plats et une boisson", "Entrée et plat, ou plat et dessert, au choix dans la carte.", "Une boisson comprise : soda, quart de vin (25 cl) ou bière pression (30 cl)"),
 sup="En soirée étape : supplément de {p}", sups="Tous les plats de la carte sont compris. Seul supplément : {p} pour « {n} » (double portion).",
 ou="ou", un="1 personne", prem="1 personne, chambre Premium", ligne="Réserver une soirée étape", deux="2 personnes, lits séparés", enote="Prix par nuit, dîner et petit-déjeuner compris. Taxe de séjour en plus : 0,78 € par adulte et par nuit. Pas de dîner le dimanche.",
 appel="Appeler pour réserver", mail="Demander par e-mail", carte="Voir la carte", sujet="Soirée étape à La Rocade", corps="Bonjour,\n\nSociété : \nNoms des personnes : \nDate d'arrivée : \nDate de départ : \nTéléphone : \n",
 ebox="Vous êtes en soirée étape ?", nourriture="Manger", boissons="Boire", chambre="Réserver une chambre", choix="Accompagnements au choix : haricots verts, légumes, purée, pâtes, riz ou frites. Deux sont compris, le troisième est à {p}.", sauces="Sauces au choix : {s}.", parfums="Parfums de glace : {s}.",
 alcool="L'abus d'alcool est dangereux pour la santé. À consommer avec modération.", allerg="Une allergie ? Dites-le-nous avant de commander. Prix en euros, taxes et service compris.", absente="La carte ne s'affiche pas pour le moment. Appelez-nous, nous vous la dirons au téléphone.", soc="Soirée étape société", dejeuner="Petit-déjeuner buffet tous les jours de 6 h 30 à 9 h 30 : 10,90 €."),
"es": dict(nav="Restaurante", titre="Restaurante La Rocade en Pamiers: carta y precios", desc="La carta del restaurante del Hotel La Rocade en Pamiers: pizzas, carnes, pasta, ensaladas y postres. Por la noche, de lunes a sábado, con reserva.",
 h1="La carta del restaurante", intro="Por la noche, de lunes a sábado, en la sala o en la terraza cubierta.", table="Reservar mesa", voir="Ver toda la carta",
 heures=[("Abierto", "de lunes a sábado, desde las 19:00"), ("Último pedido", "21:00"), ("Reserva", "por teléfono, {t}"), ("Cerrado", "los domingos")],
 soir="Esta noche: abierto desde las 19:00, con reserva", encours="Abierto esta noche: pedidos hasta las 21:00", fini="Ya no se toman pedidos esta noche", dim="Cerrado hoy, como todos los domingos",
 pub="Esta noche se cena en La Rocade", pubp="{n} pizzas, carnes, pasta y postres. Mire la carta y los precios antes de venir.", pubp2="Mire la carta y los precios antes de venir.",
 eh="Media pensión para empresas", ep="La noche, la cena y el desayuno por un solo precio. Sus empleados eligen la cena libremente, en toda la carta del restaurante.",
 f1=("Tres platos", "Entrante, plato y postre a elegir en la carta.", "Bebida aparte"), f2=("Dos platos y una bebida", "Entrante y plato, o plato y postre, a elegir en la carta.", "Una bebida incluida: refresco, jarra de vino (25 cl) o cerveza de barril (30 cl)"),
 sup="En media pensión: suplemento de {p}", sups="Todos los platos de la carta están incluidos. Único suplemento: {p} por «{n}» (ración doble).",
 ou="o", un="1 persona", prem="1 persona, habitación Premium", ligne="Reservar media pensión", deux="2 personas, camas separadas", enote="Precio por noche, cena y desayuno incluidos. Tasa turística aparte: 0,78 € por adulto y noche. Sin cena los domingos.",
 appel="Llamar para reservar", mail="Pedir por correo", carte="Ver la carta", sujet="Media pensión en La Rocade", corps="Hola:\n\nEmpresa: \nNombres: \nFecha de llegada: \nFecha de salida: \nTeléfono: \n",
 ebox="¿Viene en media pensión?", nourriture="Comer", boissons="Beber", chambre="Reservar una habitación", choix="Guarniciones a elegir: judías verdes, verduras, puré, pasta, arroz o patatas fritas. Dos incluidas, la tercera cuesta {p}.", sauces="Salsas a elegir: {s}.", parfums="Sabores de helado: {s}.",
 alcool="El abuso de alcohol es peligroso para la salud. Consuma con moderación.", allerg="¿Alguna alergia? Díganoslo antes de pedir. Precios en euros, impuestos y servicio incluidos.", absente="La carta no se muestra en este momento. Llámenos y se la contamos por teléfono.", soc="Media pensión empresas", dejeuner="Desayuno bufé todos los días de 6:30 a 9:30: 10,90 €."),
"en": dict(nav="Restaurant", titre="La Rocade restaurant in Pamiers: menu and prices", desc="The menu at Hôtel La Rocade in Pamiers: pizzas, meat, pasta, salads and desserts. Evenings, Monday to Saturday, by reservation.",
 h1="The restaurant menu", intro="Evenings, Monday to Saturday, indoors or on the covered terrace.", table="Book a table", voir="See the full menu",
 heures=[("Open", "Monday to Saturday, from 7 pm"), ("Last orders", "9 pm"), ("Reservations", "by phone, {t}"), ("Closed", "on Sundays")],
 soir="Tonight: open from 7 pm, by reservation", encours="Open tonight: last orders 9 pm", fini="Orders are closed for tonight", dim="Closed today, as every Sunday",
 pub="Dinner tonight at La Rocade", pubp="{n} pizzas, meat, pasta and desserts. See the menu and prices before you come.", pubp2="See the menu and prices before you come.",
 eh="Half board for companies", ep="Room, dinner and breakfast for one price. Your staff choose their dinner freely from the whole restaurant menu.",
 f1=("Three courses", "Starter, main and dessert, chosen from the menu.", "Drink not included"), f2=("Two courses and a drink", "Starter and main, or main and dessert, chosen from the menu.", "One drink included: soft drink, carafe of wine (25 cl) or draught beer (30 cl)"),
 sup="On half board: {p} extra", sups="Every dish on the menu is included. Only extra: {p} for “{n}” (double portion).",
 ou="or", un="1 guest", prem="1 guest, Premium room", ligne="Book half board", deux="2 guests, separate beds", enote="Price per night, dinner and breakfast included. Tourist tax extra: €0.78 per adult per night. No dinner on Sundays.",
 appel="Call to book", mail="Ask by e-mail", carte="See the menu", sujet="Half board at La Rocade", corps="Hello,\n\nCompany: \nGuest names: \nArrival date: \nDeparture date: \nPhone: \n",
 ebox="Staying on half board?", nourriture="Food", boissons="Drinks", chambre="Book a room", choix="Choose your sides: green beans, vegetables, mash, pasta, rice or fries. Two are included, a third costs {p}.", sauces="Choose your sauce: {s}.", parfums="Ice cream flavours: {s}.",
 alcool="Alcohol abuse is dangerous for your health. Please drink responsibly.", allerg="Any allergies? Tell us before you order. Prices in euros, tax and service included.", absente="The menu cannot be shown right now. Call us and we will tell you what is on.", soc="Company half board", dejeuner="Buffet breakfast every day from 6.30 to 9.30 am: €10.90."),
}
# texte de la carte | espagnol | anglais. Une description est traduite entiere, sinon morceau par morceau (virgules et « et »).
_TR = """Boissons|Bebidas|Soft drinks
Apéritifs|Aperitivos|Aperitifs
Cocktails (sans alcool)|Cócteles sin alcohol|Alcohol-free cocktails
Cocktails (avec alcool)|Cócteles con alcohol|Cocktails
Vins|Vinos|Wines
Bières|Cervezas|Beers
Digestifs|Licores|After-dinner drinks
Boissons chaudes|Bebidas calientes|Hot drinks
Entrées|Entrantes|Starters
Salades|Ensaladas|Salads
Plat du jour|Platos del día|Daily specials
Nos viandes|Carnes|Meat
Nos pâtes|Pasta|Pasta
Nos pizzas|Pizzas|Pizzas
Les suppléments|Guarniciones|Side dishes
Desserts|Postres|Desserts
Toutes nos entrées sont servies avec du pain.|Todos los entrantes se sirven con pan.|All starters are served with bread.
Coca Zéro|Coca-Cola Zero|Coke Zero
Ice tea Pêche|Té helado de melocotón|Peach iced tea
Sirop de menthe|Sirope de menta|Mint cordial
Sirop de pêche|Sirope de melocotón|Peach cordial
Sirop de cassis|Sirope de grosella negra|Blackcurrant cordial
Sirop de grenadine|Sirope de granadina|Grenadine cordial
Gingembre Citron bio (Nouveau)|Jengibre y limón ecológico (nuevo)|Organic ginger and lemon (new)
Gingembre citron certifié biologique, à déguster chaud après les repas ou glacé en ajoutant 3 ou 4 glaçons en fin d'infusion.|Jengibre y limón de cultivo ecológico, caliente después de comer o frío con 3 o 4 cubitos.|Certified organic ginger and lemon, hot after dinner or iced with 3 or 4 ice cubes.
Jus de Pomme|Zumo de manzana|Apple juice
Eau plate|Agua sin gas|Still water
Eau pétillante Perrier|Agua con gas Perrier|Perrier sparkling water
Eau pétillante San Pellegrino|Agua con gas San Pellegrino|San Pellegrino sparkling water
Eau pétillante Badoit|Agua con gas Badoit|Badoit sparkling water
Jus Multi-Fruit|Zumo multifrutas|Mixed fruit juice
Mélange de crème de cassis et de vin blanc.|Crema de grosella negra y vino blanco.|Blackcurrant liqueur and white wine.
Martini Blanc|Martini blanco|White Martini
Martini Rouge|Martini rojo|Red Martini
Gimber (sans alcool)|Gimber|Gimber
Paradise Dream (sans alcool)|Paradise Dream|Paradise Dream
Caribbean Sun (sans alcool)|Caribbean Sun|Caribbean Sun
Peace and Love (sans alcool)|Peace and Love|Peace and Love
Jungle Green (sans alcool)|Jungle Green|Jungle Green
Koyo (sans alcool)|Koyo|Koyo
Virgin Mojito (sans alcool)|Virgin Mojito|Virgin Mojito
Concentré de gingembre biologique, citron, herbes et épices.|Concentrado de jengibre ecológico, limón, hierbas y especias.|Organic ginger concentrate, lemon, herbs and spices.
Jus d'ananas, saveurs fraise, framboise, grenadine et pêche blanche.|Zumo de piña, sabores de fresa, frambuesa, granadina y melocotón blanco.|Pineapple juice with strawberry, raspberry, grenadine and white peach flavours.
Jus d'orange, parfums mangue, fruit de la passion, papaye et kiwi.|Zumo de naranja, sabores de mango, maracuyá, papaya y kiwi.|Orange juice with mango, passion fruit, papaya and kiwi flavours.
Jus d'orange, parfums jasmin, violette et hibiscus.|Zumo de naranja, aromas de jazmín, violeta e hibisco.|Orange juice with jasmine, violet and hibiscus flavours.
Jus d'orange, goûts kiwi, banane, pomme verte et aloé vera.|Zumo de naranja, sabores de kiwi, plátano, manzana verde y aloe vera.|Orange juice with kiwi, banana, green apple and aloe vera flavours.
Jus de pomme ou jus d'ananas, saveurs fraise, melon, banane et vanille.|Zumo de manzana o de piña, sabores de fresa, melón, plátano y vainilla.|Apple or pineapple juice with strawberry, melon, banana and vanilla flavours.
Menthe fraîche, citron vert, sucre et eau gazeuse.|Menta fresca, lima, azúcar y agua con gas.|Fresh mint, lime, sugar and sparkling water.
Vin Rouge|Vino tinto|Red wine
Camas Syrah Rosé|Rosado Camas Syrah|Camas Syrah rosé
Vin Blanc Sec|Vino blanco seco|Dry white wine
Jardin de Malepère AOP|Jardin de Malepère AOP|Jardin de Malepère AOP
Une robe framboise, un nez intense de petits fruits rouges. Un vin de soleil pour salades composées, grillades, pizzas et apéritifs.|Color frambuesa y aroma intenso de frutos rojos. Un vino de sol para ensaladas, carnes a la parrilla, pizzas y aperitivos.|Raspberry colour, intense red-berry nose. A sunny wine for salads, grills, pizzas and aperitifs.
IGP Côtes de Gascogne Domaine UBY. Notes florales et d'agrumes, attaque fraîche et souple.|IGP Côtes de Gascogne, Domaine UBY. Notas florales y cítricas, fresco y suave.|IGP Côtes de Gascogne, Domaine UBY. Floral and citrus notes, fresh and smooth.
Rhum de Guadeloupe, jus d'ananas, saveurs curaçao et piña colada.|Ron de Guadalupe, zumo de piña, sabores de curaçao y piña colada.|Guadeloupe rum, pineapple juice, curaçao and piña colada flavours.
Tequila mexicaine, gin, jus d'ananas, saveurs pastèque, framboise et citron.|Tequila mexicano, ginebra, zumo de piña, sabores de sandía, frambuesa y limón.|Mexican tequila, gin, pineapple juice, watermelon, raspberry and lemon flavours.
Rhum de Guadeloupe, jus d'ananas, parfums fruit du dragon, gingembre et goyave.|Ron de Guadalupe, zumo de piña, sabores de pitahaya, jengibre y guayaba.|Guadeloupe rum, pineapple juice, dragon fruit, ginger and guava flavours.
Pression Pilsner Urquell|Pilsner Urquell de barril|Draught Pilsner Urquell
Bière pression blonde Pilsner Urquell (République Tchèque).|Cerveza rubia de barril (República Checa).|Czech draught lager.
Rhum Blanc Charrette|Ron blanco Charrette|Charrette white rum
Chocolat chaud|Chocolate caliente|Hot chocolate
Café expresso|Café solo|Espresso
Café noisette|Café cortado|Espresso with a dash of milk
Café expresso avec quelques gouttes de lait.|Café solo con unas gotas de leche.|Espresso with a few drops of milk.
Décaféiné|Descafeinado|Decaf
Thés|Tés|Teas
Arôme de la gamme Café Richard au choix|Aroma a elegir de la gama Café Richard|Your choice from the Café Richard range
Assiette de saumon fumé|Plato de salmón ahumado|Smoked salmon plate
Salade verte, tranches de saumon fumé, rondelles de citron, beurre doux et beurre demi-sel.|Lechuga, lonchas de salmón ahumado, limón, mantequilla dulce y salada.|Green salad, sliced smoked salmon, lemon, unsalted and lightly salted butter.
Assiette de charcuterie|Plato de embutidos|Cold meat plate
2 jambon blanc, 2 jambon de pays, 2 chorizo, 2 rosette, 2 bacon.|2 lonchas de jamón cocido, 2 de jamón curado, 2 de chorizo, 2 de salchichón y 2 de beicon.|2 slices each of cooked ham, cured ham, chorizo, rosette salami and bacon.
Chèvre chaud au miel|Queso de cabra caliente con miel|Warm goat's cheese with honey
Salade verte, 2 tranches de pain garnies de fromage de chèvre chaud au miel de châtaigne.|Lechuga y 2 rebanadas de pan con queso de cabra caliente y miel de castaño.|Green salad, 2 slices of bread topped with warm goat's cheese and chestnut honey.
Omelette nature|Tortilla francesa|Plain omelette
Omelette aux champignons de Paris|Tortilla de champiñones|Mushroom omelette
Salade de poulet (entrée)|Ensalada de pollo (entrante)|Chicken salad (starter)
Salade César (entrée)|Ensalada César (entrante)|Caesar salad (starter)
Salade de poulet|Ensalada de pollo|Chicken salad
Salade César|Ensalada César|Caesar salad
Salade de thon|Ensalada de atún|Tuna salad
Salade verte, émincé de filet de poulet, oignons et haricots verts.|Lechuga, tiras de pechuga de pollo, cebolla y judías verdes.|Green salad, sliced chicken breast, onions and green beans.
Bacon, œuf dur, poulet, parmesan et croûtons.|Beicon, huevo duro, pollo, parmesano y picatostes.|Bacon, hard-boiled egg, chicken, parmesan and croutons.
Œuf sur plat avec jambon blanc.|Huevo frito con jamón cocido.|Fried egg with cooked ham.
Salade verte, miettes de thon, maïs doux, tomates fraîches et croûtons.|Lechuga, atún, maíz dulce, tomate fresco y picatostes.|Green salad, flaked tuna, sweetcorn, fresh tomatoes and croutons.
Poêlée campagnarde|Salteado campero|Country-style sauté
Gésiers confits de canard, champignons, ail, oignon et pommes de terre sautées.|Mollejas de pato confitadas, champiñones, ajo, cebolla y patatas salteadas.|Duck gizzard confit, mushrooms, garlic, onion and sautéed potatoes.
Saucisse|Salchicha|Sausage
Saucisse de Toulouse, frites et salade.|Salchicha de Toulouse, patatas fritas y ensalada.|Toulouse sausage, fries and salad.
Poêlée de gambas|Salteado de gambas|Pan-fried king prawns
Gambas flambées au whisky.|Gambas flambeadas al whisky.|King prawns flambéed in whisky.
Chateaubriand, filet de bœuf 180g|Chateaubriand, solomillo de ternera 180 g|Chateaubriand, beef fillet 180 g
Chateaubriand, filet de bœuf 360g|Chateaubriand, solomillo de ternera 360 g|Chateaubriand, beef fillet 360 g
180 g de filet de bœuf très tendre cuit à la poêle.|180 g de solomillo muy tierno a la sartén.|180 g of very tender pan-fried beef fillet.
360 g de filet de bœuf très tendre cuit à la poêle.|360 g de solomillo muy tierno a la sartén.|360 g of very tender pan-fried beef fillet.
Cuisse de canard confite|Muslo de pato confitado|Duck leg confit
Cuite à la poêle.|Hecho a la sartén.|Pan-fried.
Assiette de kebab|Plato de kebab|Kebab plate
Dés de gigot d'agneau macérés aux épices, accompagnés de frites.|Dados de pierna de cordero marinados con especias, con patatas fritas.|Diced leg of lamb marinated in spices, served with fries.
Magret de canard 380-400g|Magret de pato 380-400 g|Duck breast 380-400 g
Magret entier.|Magret entero.|Whole duck breast.
Pâtes bolognaise|Pasta boloñesa|Pasta bolognese
Pâtes carbonara|Pasta carbonara|Pasta carbonara
Pâtes fruits de mer|Pasta con marisco|Seafood pasta
Tagliatelles, bœuf haché mijoté avec des légumes.|Tallarines con carne picada de ternera guisada con verduras.|Tagliatelle with minced beef simmered with vegetables.
Tagliatelles, lardons fumés, oignons, champignons, crème fraîche et jaune d'œuf cru.|Tallarines, panceta ahumada, cebolla, champiñones, nata y yema de huevo cruda.|Tagliatelle, smoked bacon, onions, mushrooms, cream and raw egg yolk.
Tagliatelles, encornets, crevettes, moules et crème fraîche.|Tallarines, calamares, gambas, mejillones y nata.|Tagliatelle, squid, prawns, mussels and cream.
Pizza Végétarienne|Pizza vegetariana|Vegetarian pizza
Pizza Volaille|Pizza de pollo|Chicken pizza
Pizza 4 Fromages|Pizza cuatro quesos|Four cheese pizza
Pizza Anchois|Pizza de anchoas|Anchovy pizza
Pizza Bolognaise|Pizza boloñesa|Bolognese pizza
Pizza du Chef|Pizza del chef|Chef's pizza
Pizza Canard|Pizza de pato|Duck pizza
Pizza Chèvre|Pizza de queso de cabra|Goat's cheese pizza
Pizza Fruits de mer|Pizza de marisco|Seafood pizza
Pizza Mexicaine|Pizza mexicana|Mexican pizza
Pizza Roquefort|Pizza roquefort|Roquefort pizza
base tomate|base de tomate|tomato base
saumon fumé|salmón ahumado|smoked salmon
poivrons|pimientos|peppers
crème fraîche|nata|cream
emmental|emmental|emmental
mozzarella|mozzarella|mozzarella
olives|aceitunas|olives
chorizo|chorizo|chorizo
oignons|cebolla|onions
fromage de chèvre|queso de cabra|goat's cheese
chèvre|queso de cabra|goat's cheese
champignons|champiñones|mushrooms
cœur d'artichaut|corazón de alcachofa|artichoke heart
poulet|pollo|chicken
ananas|piña|pineapple
bleu d'auvergne|queso azul de Auvernia|Auvergne blue cheese
camembert|camembert|camembert
anchois|anchoas|anchovies
câpres|alcaparras|capers
persillade|ajo y perejil|garlic and parsley
bœuf|ternera|beef
jambon|jamón|ham
œuf|huevo|egg
émincé de gésier de canard|molleja de pato en tiras|sliced duck gizzard
lardons fumés|panceta ahumada|smoked bacon
volaille|ave|poultry
veau|ternera blanca|veal
tomates en dés|tomate en dados|diced tomatoes
miel|miel|honey
encornets|calamares|squid
crevettes|gambas|prawns
moules|mejillones|mussels
roquefort|roquefort|roquefort
Frites|Patatas fritas|Fries
Une portion de frites.|Una ración de patatas fritas.|One portion of fries.
Pâtes au beurre|Pasta con mantequilla|Buttered pasta
Purée|Puré de patatas|Mashed potato
Salade verte|Ensalada verde|Green salad
Salade verte et tomates.|Lechuga y tomate.|Green salad and tomatoes.
Vacherin glacé vanille, meringue|Vacherin helado de vainilla y merengue|Iced vanilla vacherin with meringue
Boule de glace vanille, sorbet framboise, chantilly et coulis de fruits rouges.|Helado de vainilla, sorbete de frambuesa, nata montada y salsa de frutos rojos.|Vanilla ice cream, raspberry sorbet, whipped cream and red berry coulis.
Profiteroles maison|Profiteroles caseros|Homemade profiteroles
Glace vanille et sauce chocolat maison.|Helado de vainilla y salsa de chocolate casera.|Vanilla ice cream and homemade chocolate sauce.
Crumble aux pommes|Crumble de manzana|Apple crumble
Banana split|Banana split|Banana split
Banane, 2 boules de glace au choix, sauce chocolat et crème fouettée.|Plátano, 2 bolas de helado a elegir, salsa de chocolate y nata montada.|Banana, 2 scoops of your choice, chocolate sauce and whipped cream.
Pain perdu brioché|Torrija de brioche|Brioche French toast
Avec une boule de glace vanille.|Con una bola de helado de vainilla.|With a scoop of vanilla ice cream.
Moelleux au chocolat|Coulant de chocolate|Chocolate fondant
Cœur coulant.|Corazón fundente.|Melting middle.
Glace 1 boule|Helado, 1 bola|Ice cream, 1 scoop
Glace 2 boules|Helado, 2 bolas|Ice cream, 2 scoops
Glace 3 boules|Helado, 3 bolas|Ice cream, 3 scoops
poivre|pimienta|pepper
échalote|chalota|shallot
algérienne|argelina|Algerian
andalouse|andaluza|Andalouse
samouraï|samurái|Samurai
ketchup|kétchup|ketchup
mayonnaise|mayonesa|mayonnaise
moutarde|mostaza|mustard
mangue|mango|mango
café|café|coffee
fraise|fresa|strawberry
vanille|vainilla|vanilla
pistache|pistacho|pistachio
rhum raisin|ron con pasas|rum and raisin
caramel beurre salé|caramelo salado|salted butter caramel
chocolat|chocolate|chocolate
menthe chocolat|menta y chocolate|mint chocolate
framboise|frambuesa|raspberry
cassis|grosella negra|blackcurrant
citron|limón|lemon
myrtille|arándano|blueberry"""
TERMES = {a.lower(): (b, c) for a, b, c in (x.split("|") for x in _TR.split("\n"))}
# noms identiques dans toutes les langues : rien a traduire
PROPRES = {x.lower() for x in "Coca Cola|Oasis|Fanta Orange|Fanta Citron|Sprite|Orangina|Schweppes tonic|Kir|Ricard|Vodka|Porto|Ballantines|Johnnie Walker|Swimming Pool|Bikini|69|Armagnac Sempé|Gin Hendrick's|Cognac Hennessy|Get 27|Cappuccino|Hemenex|Pizza Scandie|Pizza Atomic|Pizza Carbonara|Pizza Kebab|Pizza Savoyarde|Pizza Margarita|Pizza Reine".split("|")}

def traduire(x, l, manque=None):
    if l == "fr" or not x: return x
    k = {"es": 0, "en": 1}[l]; v = TERMES.get(x.strip().lower())
    if v: return v[k]
    if x.strip().lower() in PROPRES: return x
    bouts = [b.strip() for b in re.split(r", | et ", x.strip().rstrip(".")) if b.strip()]
    t = [TERMES.get(b.lower()) for b in bouts]
    if all(t) and len(t) > 1:
        s = ", ".join(b[k] for b in t); return s[0].upper() + s[1:] + "."
    if manque is not None: manque.append(x)
    return x

def lire():
    import restaurant
    m, _ = restaurant.carte(); cats = []
    for c in m.get("categories", []):
        L = []
        for i in c.get("items", []):
            if i.get("off") or i.get("hidden") or not isinstance(i.get("price"), (int, float)): continue
            p = (i.get("size", ""), i["price"])
            if L and L[-1]["nom"] == i["name"] and p[0]: L[-1]["prix"].append(p)   # meme vin en plusieurs tailles : une seule ligne
            else: L.append(dict(id=i["id"], nom=i["name"], desc=i.get("desc", ""), prix=[p], g=i.get("g"), alcool=bool(i.get("alcool"))))
        if L: cats.append(dict(nom=c["name"], note=c.get("note", ""), items=L, manger=L[0]["g"] != "boisson"))
    cats.sort(key=lambda c: (not c["manger"], ORDRE.index(c["nom"]) if c["nom"] in ORDRE else 50))   # tri stable : une nouvelle rubrique garde sa place
    return m, cats

def statut(l, quand=None):
    d = quand or datetime.now(ZoneInfo("Europe/Paris")); t = T[l]
    if d.weekday() == 6: return t["dim"], False
    if d.hour >= 21: return t["fini"], False
    return (t["encours"] if d.hour >= 19 else t["soir"]), True

def url(l): return "/restaurant" if l == "fr" else f"/{l}/restaurant"

def supplements(l):
    """Phrase « tout est compris, sauf… » ; rien si la carte ne se lit pas ou si le plat n'y est plus."""
    try: noms = {i["id"]: i["nom"] for c in lire()[1] for i in c["items"]}
    except Exception: return ""
    return " ".join(T[l]["sups"].format(n=traduire(noms[k], l), p=prix(p, l)) for k, p in SUPPLEMENT_ETAPE.items() if k in noms)

def etape(l, tel, tel_lien):
    """Le bloc « soiree etape » pour les societes (page d'accueil)."""
    t = T[l]; lien = f"mailto:{MAIL}?" + urllib.parse.urlencode({"subject": t["sujet"], "body": t["corps"].replace("\n", "\r\n")}, quote_via=urllib.parse.quote)
    f = lambda x: f'<div><h3>{e(x[0])}</h3><p>{e(x[1])}</p><b>{e(x[2])}</b></div>'
    return (f'<section class="b societe" id="etape"><div class="c"><div class="st"><div><h2>{e(t["eh"])}</h2><p>{e(t["ep"])}</p></div><dl><div><dt>{e(t["un"])}</dt><dd>{prix(PRIX_ETAPE[0], l)}</dd></div><div><dt>{e(t["prem"])}</dt><dd>{prix(PRIX_ETAPE[0] + 10, l)}</dd></div><div><dt>{e(t["deux"])}</dt><dd>{prix(PRIX_ETAPE[1], l)}</dd></div></dl></div>'
            f'<div class="formules">{f(t["f1"])}<span>{e(t["ou"])}</span>{f(t["f2"])}</div><p class="note">{e(supplements(l))} {e(t["enote"])}</p>'
            f'<div class="actions"><a class="bt" href="{"" if l == "fr" else "/" + l}/reserver?formule=etape&amp;adults=1">{e(t["ligne"])}</a><a class="bt clair" href="tel:{tel_lien}">{e(t["appel"])}</a><a class="bt clair" href="{e(lien)}">{e(t["mail"])}</a><a class="bt clair" href="{url(l)}">{e(t["carte"])}</a></div></div></section>')

def publicite(l, img):
    """La publicite du restaurant sur la page d'accueil : tout le panneau ouvre la carte."""
    t = T[l]
    try: _, cats = lire()
    except Exception: cats = []
    tous = {i["id"]: i for c in cats for i in c["items"]}; n = sum(len(c["items"]) for c in cats if c["nom"] == "Nos pizzas")
    L = "".join(f'<li><span>{e(traduire(tous[k]["nom"], l))}</span><i></i><b>{prix(tous[k]["prix"][0][1], l)}</b></li>' for k in VEDETTES if k in tous)
    return (f'<section class="pub" id="restaurant"><div class="im">{img}</div><div class="txt"><h2><a href="{url(l)}">{e(t["pub"])}</a></h2><p>{e(t["pubp"].format(n=n) if n > 2 else t["pubp2"])}</p>'
            + (f'<ul class="plats">{L}</ul>' if L else "") + f'<p class="st">{e(statut(l)[0])}</p><span class="bt" aria-hidden="true">{e(t["voir"])}</span></div></section>')

def page(l, tete, entete, img, tel, tel_lien, version):
    t = T[l]; m, cats = {}, []
    try: m, cats = lire()
    except Exception: pass
    tr = lambda x: traduire(x, l); liste = lambda x: ", ".join(tr(s).lower() if s.lower() in TERMES else s for s in x)
    sup = next((i["price"] for c in m.get("categories", []) for i in c.get("items", []) if i.get("id") == 900), None)
    def notes(c):
        N = [tr(c["note"])] if c["note"] else []
        if c["nom"] == "Nos viandes":
            if sup: N.append(t["choix"].format(p=prix(sup, l)))
            s = [x for g in (m.get("sauces") or {}).values() for x in g]
            if s: N.append(t["sauces"].format(s=liste(s)))
        if c["nom"] == "Desserts" and m.get("parfums"): N.append(t["parfums"].format(s=liste(m["parfums"])))
        return "".join(f'<p class="note">{e(x)}</p>' for x in N)
    def ligne(i):
        tailles = len(i["prix"]) > 1
        px = "".join(f'<span>{f"<small>{e(taille(s, l))}</small> " if s else ""}{prix(p, l)}</span>' for s, p in i["prix"])
        return f'<li{" class=tailles" if tailles else ""}><h3>{e(tr(i["nom"]))}</h3><b>{px}</b>' + (f'<p>{e(tr(i["desc"]))}</p>' if i["desc"] else "") + (f'<p class="sup">{e(t["sup"].format(p=prix(SUPPLEMENT_ETAPE[i["id"]], l)))}</p>' if i["id"] in SUPPLEMENT_ETAPE else "") + "</li>"
    num = {id(c): k for k, c in enumerate(cats)}
    rub = lambda L: "".join(f'<section class="rub" id="r{num[id(c)]}"><h2>{e(tr(c["nom"]))}</h2>{notes(c)}<ul>{"".join(ligne(i) for i in c["items"])}</ul></section>' for c in L)
    onglets = "".join(f'<a href="#r{num[id(c)]}">{e(tr(c["nom"]))}</a>' for c in cats); mange, boit = [c for c in cats if c["manger"]], [c for c in cats if not c["manger"]]
    s, ouvert = statut(l)
    corps = (f'<nav class="onglets" aria-label="{e(t["h1"])}"><div>{onglets}</div></nav><div class="lacarte">{rub(mange)}' + (f'<div class="boire">{rub(boit)}<p class="loi">{e(t["alcool"])}</p></div>' if boit else "") + f'<p class="note">{e(t["allerg"])} {e(t["dejeuner"])}</p></div>') if cats else f'<div class="lacarte"><p class="note">{e(t["absente"])}</p></div>'
    acc = "/" if l == "fr" else "/" + l; f = lambda x: f'<li><b>{e(x[0])}{" :" if l == "fr" else ":"}</b> {e(x[1])} {e(x[2])}.</li>'
    return (tete + entete + f'<main class="resto"><section class="enseigne"><div class="im">{img}</div><div class="c"><h1>{e(t["h1"])}</h1><p>{e(t["intro"])}</p><p class="st{" oui" if ouvert else ""}">{e(s)}</p><a class="bt" href="tel:{tel_lien}">{e(t["table"])}</a></div></section>'
            f'<section class="infos"><dl>{"".join(f"<div><dt>{e(a)}</dt><dd>{e(b.format(t=tel))}</dd></div>" for a, b in t["heures"])}</dl>'
            f'<aside><h2>{e(t["ebox"])}</h2><ul>{f(t["f1"])}{f(t["f2"])}</ul><p>{e(supplements(l))}</p><a href="{acc}#etape">{e(t["eh"])}</a></aside></section>{corps}</main>'
            f'<footer><div class="c"><span>Hôtel La Rocade, 18 impasse Lavoisier, 09100 Pamiers</span><a href="tel:{tel_lien}">{tel}</a><a href="/mentions-legales">{"Mentions légales" if l == "fr" else "Aviso legal" if l == "es" else "Legal notice"}</a></div></footer>'
            f'<div class="bas"><a class="bt tel" href="{acc}#resa">{e(t["chambre"])}</a><a class="bt" href="tel:{tel_lien}">{e(t["table"])}</a></div><script src="/site/site.js?v={version}"></script></body></html>')

def controler():
    """Pour /sante : combien de produits sur le site, et textes pas encore traduits."""
    _, cats = lire(); manque = []
    for c in cats:
        for x in [c["nom"], c["note"]] + [y for i in c["items"] for y in (i["nom"], i["desc"])]: traduire(x, "en", manque)
    return {"produits": sum(len(c["items"]) for c in cats), "lignes_prix": sum(len(i["prix"]) for c in cats for i in c["items"]), "rubriques": len(cats), "pas_traduits": manque[:12]}
