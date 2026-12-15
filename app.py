# Run with: streamlit run app.py
# (If that doesn't work, try: python -m streamlit run app.py
#  or on Windows: py -m streamlit run app.py)
# Libraries needed: streamlit, pandas, matplotlib, pydeck (all in requirements.txt)

"""
CS 230 Final Project: Cambridge Summer Stay Finder

Name:        Logan O'Connell
Section:     CS230-2
Dataset:     Inside Airbnb, Cambridge, MA: airbnb_camb_listings.csv and
             airbnb_camb_reviews.csv (in the data folder)
App URL:     https://cambridge-airbnb-finder-sv9rpmpjgmvknv2vmfb9kc.streamlit.app/
LLM(s) used: Claude (Anthropic)
References:  CS 230 lectures (bi3mer.github.io/lectures/cs230), Streamlit docs,
             PyDeck docs (deckgl.readthedocs.io) for the map

Description:
This app helps a college student with a summer internship in Cambridge
find an affordable Airbnb. It answers three questions:
  1. Which listings in the chosen neighborhoods and room type are under my
     nightly budget and allow a stay as long as mine? (map + table)
  2. How does the median nightly price compare across neighborhoods?
     (bar chart)
  3. How has review activity (a stand-in for demand) changed by month in a
     neighborhood over the years I pick? (line chart)
"""

#[DEPLOY] IDENTIFY & EXPLAIN
# Link: https://cambridge-airbnb-finder-sv9rpmpjgmvknv2vmfb9kc.streamlit.app/
#
# I put app.py, my data folder, and requirements.txt on GitHub, then
# connected the repo to Streamlit Community Cloud to publish the app.
# - Files: the file paths are relative (like data/airbnb_camb_listings.csv)
#   and start from the folder app.py is in. That way the data still loads
#   on someone else's computer, or if they run it from a different folder.
# - Libraries: Streamlit Cloud reads requirements.txt and installs what's
#   in it (streamlit, pandas, matplotlib for the charts, pydeck for the map).
# - Favorites: Streamlit Cloud wipes favorites.csv every time the app
#   restarts. When the file isn't there, load_favorites() gives back an
#   empty list so the app doesn't crash.

import os

import matplotlib.pyplot as plt
import pandas as pd
import pydeck as pdk
import streamlit as st

# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

# APP_FOLDER is wherever app.py is saved. Building the paths from there
# means the app can find the data no matter what folder the terminal is in.
APP_FOLDER = os.path.dirname(os.path.abspath(__file__))
LISTINGS_FILE = os.path.join(APP_FOLDER, "data", "airbnb_camb_listings.csv")
REVIEWS_FILE = os.path.join(APP_FOLDER, "data", "airbnb_camb_reviews.csv")
FAVORITES_FILE = os.path.join(APP_FOLDER, "favorites.csv")  # gets made the first time someone saves a listing

#[DICT_DRIVEN] IDENTIFY & EXPLAIN
# Everything about each room type lives in ROOM_TYPES: the button label,
# the map color, the bar color, and the description on the Home page.
# If I want to change a color or add a room type, this is the only place
# I have to touch. LABEL_TO_ROOM_TYPE works the other way, turning the
# label the user clicks into the name the data uses. PAGES does the same
# kind of thing for the sidebar.
# Example: user clicks "Entire place"
#   -> LABEL_TO_ROOM_TYPE["Entire place"] = "Entire home/apt"
#   -> map dots are blue [31, 119, 180] and the bars are "#1f77b4"
ROOM_TYPES = {
    "Entire home/apt": {
        "label": "Entire place",
        "map_color": [31, 119, 180],
        "chart_color": "#1f77b4",
        "description": "The whole apartment or house to yourself.",
    },
    "Private room": {
        "label": "Private room",
        "map_color": [255, 127, 14],
        "chart_color": "#ff7f0e",
        "description": "Your own bedroom; kitchen and living space are shared.",
    },
    "Hotel room": {
        "label": "Hotel room",
        "map_color": [44, 160, 44],
        "chart_color": "#2ca02c",
        "description": "A room in a hotel or boutique hotel listed on Airbnb.",
    },
}

# Flips ROOM_TYPES around so I can look up the data name from the label.
LABEL_TO_ROOM_TYPE = {}
for room_type, info in ROOM_TYPES.items():
    LABEL_TO_ROOM_TYPE[info["label"]] = room_type

# The sidebar pages, plus the short description shown under each one.
PAGES = {
    "Home": "Start here: what the app does and how to read it.",
    "Find a Place": "Question 1: listings that fit your neighborhoods, room type, budget and stay.",
    "Compare Prices": "Question 2: median nightly price by neighborhood.",
    "Demand Over Time": "Question 3: reviews per month as a sign of how busy a neighborhood is.",
    "My Favorites": "Listings you saved from Find a Place.",
}

SUMMER_MONTHS = ["06", "07", "08"]  # June, July, August
ALL_MONTHS = ["01", "02", "03", "04", "05", "06", "07", "08", "09", "10", "11", "12"]


# ---------------------------------------------------------------------------
# Loading and cleaning the data
# ---------------------------------------------------------------------------

def load_listings(path=LISTINGS_FILE):
    # Load the listings and clean up the columns I use.
    listings = pd.read_csv(path)

    #[STR_CLEAN] IDENTIFY & EXPLAIN
    # Some listing names are blank or have extra spaces around them.
    # .fillna puts "Unnamed listing" in the blank ones and .str.strip cuts
    # off the spaces at the start and end.
    # The price part is just in case: some Inside Airbnb files have prices
    # written like "$1,250.00". .str.replace takes out the "$" and the ","
    # and pd.to_numeric turns what's left into a number. My file already
    # has prices as numbers (like 356.0), so nothing changes for my data.
    # Example: "  Sunny room near MIT " -> "Sunny room near MIT"
    #          blank name -> "Unnamed listing"
    listings["name"] = listings["name"].fillna("Unnamed listing").astype(str).str.strip()
    price_text = listings["price"].astype(str).str.replace("$", "").str.replace(",", "")
    listings["price"] = pd.to_numeric(price_text, errors="coerce")

    # No minimum stay listed means no minimum, so I use 1 night.
    listings["minimum_nights"] = listings["minimum_nights"].fillna(1).astype(int)

    # I drop listings with no location since they can't show on the map.
    # Listings with no price stay in, because their reviews still count on
    # the Demand Over Time page.
    listings = listings.dropna(subset=["latitude", "longitude"])
    return listings


def load_reviews(path=REVIEWS_FILE):
    # Each row is one review. Dates look like "2021-07-29", so the first
    # 7 characters give the month and the first 4 give the year. Reviews
    # without a date can't be counted in a month, so I drop them.
    reviews = pd.read_csv(path)
    reviews = reviews.dropna(subset=["date"])
    reviews["month"] = reviews["date"].astype(str).str[:7]
    reviews["year"] = pd.to_numeric(reviews["date"].astype(str).str[:4], errors="coerce")
    reviews = reviews.dropna(subset=["year"])
    reviews["year"] = reviews["year"].astype(int)
    return reviews


# ---------------------------------------------------------------------------
# Analysis functions
# ---------------------------------------------------------------------------

#[REUSE_FUNC] IDENTIFY & EXPLAIN
# Returns the neighborhood names, with the ones that have the most listings
# first. Two pages call it. Find a Place leaves include_all at its default
# (False) to make the checkboxes. Demand Over Time sets include_all=True so
# "All of Cambridge" shows up as the first option in the dropdown.
# Example: Cambridgeport has 120 listings, Agassiz has 9
#   neighborhood_list(priced) -> ["Cambridgeport", "Agassiz"]
#   neighborhood_list(priced, include_all=True)
#     -> ["All of Cambridge", "Cambridgeport", "Agassiz"]
def neighborhood_list(priced, include_all=False):
    names = []
    if include_all:
        names.append("All of Cambridge")
    for name in priced["neighbourhood"].value_counts().index:
        names.append(name)
    return names


def filter_listings(listings, neighborhoods, room_type, max_price, nights=70):
    # A listing has to pass all four checks: it's in one of the picked
    # neighborhoods, it's the right room type, it's within budget, and its
    # minimum stay isn't longer than mine. Cheapest comes first.
    matches = listings[
        (listings["neighbourhood"].isin(neighborhoods))
        & (listings["room_type"] == room_type)
        & (listings["price"] <= max_price)
        & (listings["minimum_nights"] <= nights)
    ]
    return matches.sort_values("price")


#[AI_REWRITE] REVISE / REWRITE
# The AI's version is commented out below. It crammed both filters into one
# long line with & and a bunch of parentheses, so it was hard to read. It
# also named the results medians and counts even though they were tables.
# I split it up so every line does one thing, and gave each step a comment:
# filter by room type, filter by reviews, then build the two pivot tables.
# I called them median_table and count_table so you can tell what they are,
# and the last step grabs the price column out of each. It gives the same
# result as the AI's, so the Compare Prices page didn't need any changes.
# Example: Agassiz $90, Agassiz $110, Cambridgeport $80
#   -> medians: Cambridgeport 80, Agassiz 100
#   -> counts: Agassiz 2, Cambridgeport 1
#
# def price_by_neighborhood(listings, room_type, min_reviews=0):
#     # Median price and number of listings for each neighborhood, cheapest
#     # first. Median is used because a few very expensive listings pull the
#     # average up.
#     subset = listings[
#         (listings["room_type"] == room_type) & (listings["number_of_reviews"] >= min_reviews)
#     ]
#     # pivot_table on an empty table has no "price" column and crashes, so
#     # stop here and let the page show a message instead.
#     if len(subset) == 0:
#         return None, None
#     medians = subset.pivot_table(index="neighbourhood", values="price", aggfunc="median")
#     counts = subset.pivot_table(index="neighbourhood", values="price", aggfunc="count")
#     medians = medians.sort_values("price")
#     return medians["price"], counts["price"]

def price_by_neighborhood(listings, room_type, min_reviews=0):
    # Step 1: only keep the room type the user chose.
    subset = listings[listings["room_type"] == room_type]

    # Step 2: only keep listings that have at least min_reviews reviews.
    subset = subset[subset["number_of_reviews"] >= min_reviews]

    # Step 3: if there's nothing left, send back None so the page can show
    # a warning. (pivot_table breaks if the table is empty.)
    if len(subset) == 0:
        return None, None

    # Step 4: make a table of the median price in each neighborhood. I went
    # with the median because a few super expensive listings throw off the
    # average.
    median_table = subset.pivot_table(index="neighbourhood", values="price", aggfunc="median")

    # Step 5: make a table of how many listings are in each neighborhood.
    count_table = subset.pivot_table(index="neighbourhood", values="price", aggfunc="count")

    # Step 6: put the medians in order from cheapest to most expensive.
    median_table = median_table.sort_values("price")

    # Step 7: return only the price column from each table.
    return median_table["price"], count_table["price"]


def reviews_per_month(reviews, listings, neighborhood, start_year, end_year):
    # Counts the reviews in each month for one neighborhood (or the whole
    # city) between the two years. Months with no reviews still show up as 0.
    if neighborhood == "All of Cambridge":
        chosen = reviews
    else:
        ids = listings[listings["neighbourhood"] == neighborhood]["id"]
        chosen = reviews[reviews["listing_id"].isin(ids)]

    chosen = chosen[(chosen["year"] >= start_year) & (chosen["year"] <= end_year)]

    # Make a list of every month in the range so empty months show as 0.
    # I stop at the last month in the file, since the data ends partway
    # through the last year.
    last_month = reviews["month"].max()
    month_list = []
    for year in range(start_year, end_year + 1):
        for month in ALL_MONTHS:
            label = f"{year}-{month}"
            if label <= last_month:
                month_list.append(label)

    counts = chosen["month"].value_counts().reindex(month_list, fill_value=0)
    return counts


def busiest_month(counts):
    # Goes through every month one at a time and remembers the one with the
    # most reviews so far. Whatever it remembers at the end is the busiest.
    top_month = ""
    top_count = -1
    for month in counts.index:
        if counts[month] > top_count:
            top_count = counts[month]
            top_month = month
    return top_month, top_count


#[FILE_IO] IDENTIFY & EXPLAIN
# This is how users save listings they like to favorites.csv.
# save_favorite() opens the file in "a" mode and adds one line to the end.
# load_favorites() reads the file line by line, splits each line at the
# commas, and turns it into a dictionary. The Clear all favorites button
# opens it in "w" mode, which erases everything. I take commas out of the
# names first so they don't throw off the columns.
# Example: save_favorite(12345, "Sunny room", "Cambridgeport", 185.0)
#   writes: 12345,Sunny room,Cambridgeport,185
#   reading it gives: {"id": "12345", "name": "Sunny room",
#                      "neighborhood": "Cambridgeport", "price": "185"}
def load_favorites(path=FAVORITES_FILE):
    # Turns the favorites file into a list of dictionaries, one for each
    # saved listing. Every line is: id,name,neighborhood,price
    favorites = []
    try:
        with open(path, "r") as file:
            for line in file:
                parts = line.strip().split(",")
                if len(parts) == 4:
                    favorites.append({
                        "id": parts[0],
                        "name": parts[1],
                        "neighborhood": parts[2],
                        "price": parts[3],
                    })
    except FileNotFoundError:
        favorites = []  # the file doesn't exist yet because nothing's been saved
    return favorites


def save_favorite(listing_id, name, neighborhood, price, path=FAVORITES_FILE):
    # Adds one listing to the bottom of the favorites file. I swap commas in
    # the name and neighborhood for spaces so they don't make extra columns.
    name = str(name).replace(",", " ")
    neighborhood = str(neighborhood).replace(",", " ")
    with open(path, "a") as file:
        file.write(f"{listing_id},{name},{neighborhood},{price:.0f}\n")


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------

def page_home(priced):
    st.write(
        "Landing a summer internship in Cambridge is exciting; finding a place "
        "to stay for 10 to 12 weeks is less fun. This app uses Airbnb data for "
        f"**{len(priced):,} Cambridge listings** to help you see where you can "
        "afford to live, how prices compare by neighborhood, and when demand is highest."
    )
    st.header("Room types")
    for room_type, info in ROOM_TYPES.items():
        count = len(priced[priced["room_type"] == room_type])
        st.write(f"- **{info['label']}** ({count} listings): {info['description']}")

    st.header("Cautions")
    st.write(
        "- Prices are the **listed nightly price** when the data was collected. "
        "Summer prices and long-stay discounts can be different.\n"
        "- Listings with no price are left out of the map and price pages.\n"
        "- Reviews only count guests who left one, so they show *relative* "
        "demand, not the exact number of stays."
    )


def page_find_a_place(priced):
    st.write(
        "Check the neighborhoods you'd consider, then pick a room type, your "
        "nightly budget, and how many nights you need."
    )

    # A checkbox for every neighborhood, starting with the biggest ones,
    # spread across three columns.
    st.header("Neighborhoods")
    neighborhood_counts = priced["neighbourhood"].value_counts()
    left, middle, right = st.columns(3)
    columns = [left, middle, right]
    neighborhoods = []
    for i, name in enumerate(neighborhood_list(priced)):
        with columns[i % 3]:
            if st.checkbox(f"{name} ({neighborhood_counts[name]})"):
                neighborhoods.append(name)

    col1, col2, col3 = st.columns(3)
    with col1:
        labels = []
        for info in ROOM_TYPES.values():
            labels.append(info["label"])
        room_label = st.radio("Room type", labels)
        room_type = LABEL_TO_ROOM_TYPE[room_label]
    with col2:
        max_price = st.slider("Max price per night ($)", 25, 1000, 200, step=25)
    with col3:
        nights = st.number_input("Length of your stay (nights)", min_value=1,
                                 max_value=365, value=70, step=1)

    if len(neighborhoods) == 0:
        st.warning("Check at least one neighborhood to see listings.")
        return

    results = filter_listings(priced, neighborhoods, room_type, max_price, nights)
    if len(results) == 0:
        st.warning(
            "No listings match. Try raising your max price, adding "
            "neighborhoods, or choosing a different room type."
        )
        return

    average = results["price"].mean()
    m1, m2, m3 = st.columns(3)
    with m1:
        st.metric("Matching listings", len(results))
    with m2:
        st.metric("Cheapest per night", f"${results['price'].min():.0f}")
    with m3:
        st.metric(f"Average cost for {nights} nights", f"${average * nights:,.0f}")

    # --- Map ---
    # I add the color and radius columns to results first and then pick out
    # the columns the map needs. Doing it the other way around gave me a
    # pandas warning.
    colors = []
    for i in range(len(results)):
        colors.append(ROOM_TYPES[room_type]["map_color"])
    results["color"] = colors
    # Cheaper listings get bigger dots so the good deals are easy to spot.
    results["radius"] = 40 + (max_price - results["price"]) / max_price * 80
    map_data = results[["name", "neighbourhood", "price", "minimum_nights",
                        "number_of_reviews", "latitude", "longitude", "color", "radius"]]

    layer = pdk.Layer(
        "ScatterplotLayer",
        data=map_data,
        get_position="[longitude, latitude]",
        get_fill_color="color",
        get_radius="radius",
        opacity=0.75,
        pickable=True,
    )
    view = pdk.ViewState(
        latitude=map_data["latitude"].mean(),
        longitude=map_data["longitude"].mean(),
        zoom=13,
    )
    tooltip = {
        "html": "<b>{name}</b><br/>{neighbourhood}<br/>${price} per night<br/>"
                "Minimum stay: {minimum_nights} nights<br/>{number_of_reviews} reviews",
    }
    st.pydeck_chart(pdk.Deck(layers=[layer], initial_view_state=view, tooltip=tooltip))
    st.write("Bigger dots are cheaper. Hover over a dot for details.")

    # --- Table ---
    st.dataframe(results[["name", "neighbourhood", "price", "minimum_nights",
                          "number_of_reviews"]])

    # --- Save a favorite ---
    st.header("Save a favorite")
    # I put the neighborhood in each label so two listings with the same
    # name and price don't overwrite each other in the dictionary.
    choices = {}
    for index in results.index:
        label = (f"{results['name'][index]} - {results['neighbourhood'][index]} "
                 f"(${results['price'][index]:.0f}/night)")
        choices[label] = index
    picked = st.selectbox("Pick a listing to save", list(choices.keys()))

    if st.button("Save to favorites"):
        index = choices[picked]
        listing_id = str(results["id"][index])

        #[LIST_OF_DICTS] IDENTIFY & EXPLAIN
        # load_favorites() hands back a list of dictionaries, one for every
        # saved listing. This loop pulls the id out of each one so I can see
        # if the listing is already saved, which stops it from being saved
        # twice.
        # Example: [{"id": "12345", ...}, {"id": "67890", ...}]
        #   -> saved_ids = ["12345", "67890"]
        #   saving 12345 again -> "That listing is already in your favorites."
        saved_ids = []
        for favorite in load_favorites():
            saved_ids.append(favorite["id"])
        if listing_id in saved_ids:
            st.warning("That listing is already in your favorites.")
        else:
            save_favorite(listing_id, results["name"][index],
                          results["neighbourhood"][index], results["price"][index])
            st.write(f"Saved **{results['name'][index]}**. See it on the My Favorites page.")


def page_compare_prices(priced):
    st.write(
        "Which neighborhoods are cheapest for the kind of place you want? "
        "Only listings with at least the number of reviews you choose are "
        "counted, which leaves out brand-new or inactive listings."
    )
    col1, col2 = st.columns(2)
    with col1:
        # Uses the same labels as Find a Place, and LABEL_TO_ROOM_TYPE turns
        # the label back into the name the data uses.
        room_label = st.selectbox("Room type", list(LABEL_TO_ROOM_TYPE.keys()))
        room_type = LABEL_TO_ROOM_TYPE[room_label]
    with col2:
        min_reviews = st.slider("Minimum number of reviews", 0, 100, 5, step=5)

    medians, counts = price_by_neighborhood(priced, room_type, min_reviews)
    if medians is None:
        st.warning("No listings have that many reviews for this room type. Lower the minimum.")
        return

    # Each bar label also shows how many listings it's based on, like
    # "Agassiz (n=9)", so you can tell which bars only have a few listings.
    bar_labels = []
    bar_values = []
    for name in medians.index:
        bar_labels.append(f"{name} (n={counts[name]})")
        bar_values.append(medians[name])
    chart_data = pd.Series(bar_values, index=bar_labels)

    fig, ax = plt.subplots(figsize=(10, 5))
    chart_data.plot(
        kind="bar",
        ax=ax,
        color=ROOM_TYPES[room_type]["chart_color"],
        title=f"Median nightly price by neighborhood: {ROOM_TYPES[room_type]['label']}",
        xlabel="Neighborhood (number of listings)",
        ylabel="Median price per night (USD)",
        rot=45,
        legend=False,
    )
    st.pyplot(fig)

    st.write(
        "Why median and not average? A few luxury listings (one is over "
        "$6,000/night) pull the average far above what a typical listing "
        "costs. Bars with a small n rest on only a few listings, so treat them "
        "with caution."
    )


def page_demand_over_time(priced, listings, reviews):
    st.write(
        "Each review means a guest stayed, so more reviews in a month means "
        "more demand. Use this to see how busy summer is compared with the "
        "rest of the year."
    )
    options = neighborhood_list(priced, include_all=True)

    col1, col2 = st.columns(2)
    with col1:
        neighborhood = st.selectbox("Neighborhood", options)
    with col2:
        first = int(reviews["year"].min())
        last = int(reviews["year"].max())
        if first == last:
            # A slider needs a different start and end, so if the data is
            # only one year there's nothing to slide.
            start_year = first
            end_year = last
            st.write(f"The data only covers {first}.")
        else:
            # max() makes sure the starting value isn't before the first
            # year. Otherwise the slider crashes if there's less than 5
            # years of data.
            start_year = st.slider("Start year", first, last, max(first, last - 5))
            end_year = st.slider("End year", first, last, last)

    if start_year > end_year:
        st.warning("The start year is after the end year. Move one of the sliders.")
        return

    counts = reviews_per_month(reviews, listings, neighborhood, start_year, end_year)
    if counts.sum() == 0:
        st.warning("No reviews for that neighborhood in those years. Try a wider range.")
        return

    # This builds a second line that only has numbers for June, July, and
    # August, so summer shows up in its own color on the chart.
    summer_values = []
    summer_total = 0
    summer_months = 0
    other_total = 0
    other_months = 0
    for month in counts.index:
        if month[5:7] in SUMMER_MONTHS:
            summer_values.append(counts[month])
            summer_total += counts[month]
            summer_months += 1
        else:
            summer_values.append(None)
            other_total += counts[month]
            other_months += 1
    summer = pd.Series(summer_values, index=counts.index, dtype=float)

    fig, ax = plt.subplots(figsize=(10, 4))
    counts.plot(ax=ax, color="#1f77b4",
                title=f"Reviews per month: {neighborhood} ({start_year}-{end_year})",
                xlabel="Month", ylabel="Number of reviews", rot=45)
    summer.plot(ax=ax, color="#ff7f0e", xlabel="Month", ylabel="Number of reviews")
    ax.legend(["Reviews per month", "Summer months (Jun-Aug)"])
    st.pyplot(fig)

    # Compares an average summer month with an average non-summer month.
    if summer_months > 0 and other_months > 0 and other_total > 0:
        summer_avg = summer_total / summer_months
        other_avg = other_total / other_months
        pct = (summer_avg / other_avg - 1) * 100
        if pct >= 0:
            word = "more"
        else:
            word = "fewer"
        st.write(
            f"An average summer month had **{summer_avg:.0f} reviews**, about "
            f"**{abs(pct):.0f}% {word}** than other months ({other_avg:.0f})."
        )

    #[MANUAL_CALC] IDENTIFY & EXPLAIN
    # busiest_month() finds the month with the most reviews using my own
    # loop. It checks each month and holds on to whichever one is the
    # highest so far. Then I compare its answer to pandas counts.max() to
    # make sure my loop got it right.
    # Example: June 40, July 55, August 48
    #   40 is the highest so far -> June
    #   55 beats 40 -> July
    #   48 doesn't beat 55 -> still July
    #   my loop says 55 and counts.max() says 55 -> they match
    top_month, top_count = busiest_month(counts)
    st.write(f"Busiest month: **{top_month}** with **{top_count} reviews**.")
    if top_count == counts.max():
        st.write(f"Check: pandas .max() also gives {counts.max()}, so the loop is correct.")
    else:
        st.warning(f"The loop found {top_count} but pandas .max() found {counts.max()}.")

    # This is what I added for INPUT_CHECK (the label is at the bottom of the
    # file). The COVID note only shows up if 2020 is in the years picked.
    if start_year <= 2020 and end_year >= 2020:
        st.write("Caution: the big dip in 2020 is COVID-19.")
    st.write(
        "Caution: the last month may be incomplete because the data was "
        "collected partway through it."
    )


def page_favorites():
    favorites = load_favorites()
    if len(favorites) == 0:
        st.warning("You haven't saved any listings yet. Save one from the Find a Place page.")
        return

    if len(favorites) == 1:
        st.write("You have **1** saved listing.")
    else:
        st.write(f"You have **{len(favorites)}** saved listings.")
    st.dataframe(pd.DataFrame(favorites))

    if st.button("Clear all favorites"):
        with open(FAVORITES_FILE, "w") as file:
            file.write("")
        st.write("Favorites cleared. Click another page and come back to see the change.")

    st.write(
        "Note: on the live Streamlit Cloud app, favorites are reset whenever "
        "the app restarts, because the server doesn't keep files permanently."
    )


# ---------------------------------------------------------------------------
# App starts here
# ---------------------------------------------------------------------------

st.title("Cambridge Summer Stay Finder")

with st.sidebar:
    page = st.radio("Go to", list(PAGES.keys()))
    st.write(PAGES[page])

#[INPUT_CHECK] AUGMENT
# What the AI's code already did: the try/except catches missing or broken
# data files and shows a warning instead of a big red error. The if
# statements on each page warn the user when no neighborhoods are checked,
# nothing is in their budget, no listings have enough reviews, the start
# year comes after the end year, or a listing is already saved.
# What I added: the COVID note on Demand Over Time used to show up every
# time, even when 2020 wasn't on the chart. I added an if statement so it
# only shows when 2020 is between the start and end years.
# Example: Start 2022, End 2024 -> 2022 <= 2020 is False -> no COVID note
#          Start 2019, End 2021 -> 2019 <= 2020 and 2021 >= 2020 -> note shows
try:
    listings = load_listings()
    reviews = load_reviews()
    data_loaded = True
except FileNotFoundError:
    st.warning("Data files not found. Make sure the data folder is next to app.py.")
    data_loaded = False
except KeyError:
    st.warning("The data files are missing a column the app needs.")
    data_loaded = False
except ValueError:
    st.warning("The data files couldn't be read. Check that they're the right CSVs.")
    data_loaded = False

if data_loaded and len(reviews) == 0:
    st.warning("The reviews file has no usable dates, so the app can't run.")
    data_loaded = False

if data_loaded:
    # The map and price pages only use listings that have a price.
    priced = listings.dropna(subset=["price"])

    st.header(page)
    if page == "Home":
        page_home(priced)
    elif page == "Find a Place":
        page_find_a_place(priced)
    elif page == "Compare Prices":
        page_compare_prices(priced)
    elif page == "Demand Over Time":
        page_demand_over_time(priced, listings, reviews)
    else:
        page_favorites()
