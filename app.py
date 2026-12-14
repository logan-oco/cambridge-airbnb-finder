
"""
CS 230 Final Project: Cambridge Summer Stay Finder
 
Name:        Logan O'Connell
Section:     [your section]
Dataset:     Inside Airbnb, Cambridge, MA: airbnb_camb_listings.csv and
             airbnb_camb_reviews.csv (in the data folder)
App URL:     [paste your Streamlit Community Cloud link here]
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
 
import os
 
import matplotlib.pyplot as plt
import pandas as pd
import pydeck as pdk
import streamlit as st
 
# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------
 
# Relative paths so the app runs on another computer and on Streamlit Cloud.
LISTINGS_FILE = os.path.join("data", "airbnb_camb_listings.csv")
REVIEWS_FILE = os.path.join("data", "airbnb_camb_reviews.csv")
FAVORITES_FILE = "favorites.csv"  # created the first time a listing is saved
 
# One entry per room type. The radio buttons, map colors, bar colors and the
# Home page descriptions all come from this dictionary.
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
 
# Lookup table to go from the label the user clicks back to the data value.
LABEL_TO_ROOM_TYPE = {}
for room_type, info in ROOM_TYPES.items():
    LABEL_TO_ROOM_TYPE[info["label"]] = room_type
 
# Pages in the sidebar and the description shown under each one.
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
    # Read the listings file and clean the columns the app uses.
    listings = pd.read_csv(path)
 
    # Some Inside Airbnb files store price as text like "$1,250.00", so
    # remove "$" and "," and turn it into a number. Anything that can't be
    # converted becomes missing (NaN).
    price_text = listings["price"].astype(str).str.replace("$", "").str.replace(",", "")
    listings["price"] = pd.to_numeric(price_text, errors="coerce")
 
    # Blank names get a placeholder; extra spaces are removed.
    listings["name"] = listings["name"].fillna("Unnamed listing").str.strip()
 
    # A missing minimum stay means there is no minimum, so use 1 night.
    listings["minimum_nights"] = listings["minimum_nights"].fillna(1).astype(int)
 
    # Listings without a location can't go on the map. Listings without a
    # price are KEPT here because their reviews still count on the Demand page.
    listings = listings.dropna(subset=["latitude", "longitude"])
    return listings
 
 
def load_reviews(path=REVIEWS_FILE):
    # Read the reviews file (one row per review). Dates look like
    # "2021-07-29", so the first 7 characters are the month and the first
    # 4 are the year.
    reviews = pd.read_csv(path)
    reviews["month"] = reviews["date"].str[:7]
    reviews["year"] = pd.to_numeric(reviews["date"].str[:4])
    return reviews
 
 
# ---------------------------------------------------------------------------
# Analysis functions
# ---------------------------------------------------------------------------
 
def neighborhood_list(priced, include_all=False):
    # Neighborhood names, biggest first. Used for the checkboxes on Find a
    # Place and the dropdown on Demand Over Time, which adds an
    # "All of Cambridge" option at the top.
    names = []
    if include_all:
        names.append("All of Cambridge")
    for name in priced["neighbourhood"].value_counts().index:
        names.append(name)
    return names
 
 
def filter_listings(listings, neighborhoods, room_type, max_price, nights=70):
    # Four conditions joined with &: the right neighborhoods, the right room
    # type, at or under the budget, and a minimum stay no longer than mine.
    matches = listings[
        (listings["neighbourhood"].isin(neighborhoods))
        & (listings["room_type"] == room_type)
        & (listings["price"] <= max_price)
        & (listings["minimum_nights"] <= nights)
    ]
    return matches.sort_values("price")
 
 
def price_by_neighborhood(listings, room_type, min_reviews=0):
    # Median price and number of listings for each neighborhood, cheapest
    # first. Median is used because a few very expensive listings pull the
    # average up.
    subset = listings[
        (listings["room_type"] == room_type) & (listings["number_of_reviews"] >= min_reviews)
    ]
    # pivot_table on an empty table has no "price" column and crashes, so
    # stop here and let the page show a message instead.
    if len(subset) == 0:
        return None, None
    medians = subset.pivot_table(index="neighbourhood", values="price", aggfunc="median")
    counts = subset.pivot_table(index="neighbourhood", values="price", aggfunc="count")
    medians = medians.sort_values("price")
    return medians["price"], counts["price"]
 
 
def reviews_per_month(reviews, listings, neighborhood, start_year, end_year):
    # Count reviews in each month for one neighborhood (or all of Cambridge)
    # between the two years, including months with zero reviews.
    if neighborhood == "All of Cambridge":
        chosen = reviews
    else:
        ids = listings[listings["neighbourhood"] == neighborhood]["id"]
        chosen = reviews[reviews["listing_id"].isin(ids)]
 
    chosen = chosen[(chosen["year"] >= start_year) & (chosen["year"] <= end_year)]
 
    # Every month in the range, so months with no reviews show as 0. Months
    # after the last review in the file are skipped, because the data stops
    # partway through the final year.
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
    # Find the month with the most reviews by checking every month in a
    # loop, keeping track of the highest count seen so far.
    top_month = ""
    top_count = -1
    for month in counts.index:
        if counts[month] > top_count:
            top_count = counts[month]
            top_month = month
    return top_month, top_count
 
 
def load_favorites(path=FAVORITES_FILE):
    # Read the favorites file into a list of dictionaries, one per saved
    # listing. Each line looks like: id,name,neighborhood,price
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
        favorites = []  # nothing has been saved yet
    return favorites
 
 
def save_favorite(listing_id, name, neighborhood, price, path=FAVORITES_FILE):
    # Add one listing to the end of the favorites file. Commas are removed
    # from the name so they don't split it into extra columns.
    name = name.replace(",", " ")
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
 
    # One checkbox per neighborhood, biggest neighborhoods first.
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
    map_data = results[["name", "neighbourhood", "price", "minimum_nights",
                        "number_of_reviews", "latitude", "longitude"]]
    colors = []
    for i in range(len(map_data)):
        colors.append(ROOM_TYPES[room_type]["map_color"])
    map_data["color"] = colors
    # Bigger dots for cheaper listings so the best deals stand out.
    map_data["radius"] = 40 + (max_price - map_data["price"]) / max_price * 80
 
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
    choices = {}
    for index in results.index:
        label = f"{results['name'][index]} (${results['price'][index]:.0f}/night)"
        choices[label] = index
    picked = st.selectbox("Pick a listing to save", list(choices.keys()))
 
    if st.button("Save to favorites"):
        index = choices[picked]
        listing_id = str(results["id"][index])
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
        room_type = st.selectbox("Room type", list(ROOM_TYPES.keys()))
    with col2:
        min_reviews = st.slider("Minimum number of reviews", 0, 100, 5, step=5)
 
    medians, counts = price_by_neighborhood(priced, room_type, min_reviews)
    if medians is None:
        st.warning("No listings have that many reviews for this room type. Lower the minimum.")
        return
 
    # Put the number of listings under each neighborhood name, e.g.
    # "Agassiz (n=9)", so the user knows which bars rest on few listings.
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
        start_year = st.slider("Start year", first, last, last - 5)
        end_year = st.slider("End year", first, last, last)
 
    if start_year > end_year:
        st.warning("The start year is after the end year. Move one of the sliders.")
        return
 
    counts = reviews_per_month(reviews, listings, neighborhood, start_year, end_year)
    if counts.sum() == 0:
        st.warning("No reviews for that neighborhood in those years. Try a wider range.")
        return
 
    # A second line that only has values in June, July and August, so the
    # summer months stand out in a different color.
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
    summer = pd.Series(summer_values, index=counts.index)
 
    fig, ax = plt.subplots(figsize=(10, 4))
    counts.plot(ax=ax, color="#1f77b4",
                title=f"Reviews per month: {neighborhood} ({start_year}-{end_year})",
                xlabel="Month", ylabel="Number of reviews", rot=45)
    summer.plot(ax=ax, color="#ff7f0e", xlabel="Month", ylabel="Number of reviews")
    ax.legend(["Reviews per month", "Summer months (Jun-Aug)"])
    st.pyplot(fig)
 
    # Average summer month vs. average other month.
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
    # Busiest month: my loop vs. pandas .max(), to check they agree.
    top_month, top_count = busiest_month(counts)
    st.write(f"Busiest month: **{top_month}** with **{top_count} reviews**.")
    if top_count == counts.max():
        st.write(f"Check: pandas .max() also gives {counts.max()}, so the loop is correct.")
    else:
        st.warning(f"The loop found {top_count} but pandas .max() found {counts.max()}.")
 
    st.write(
        "Caution: the big dip in 2020 is COVID-19, and the last month may be "
        "incomplete because the data was collected partway through it."
    )
 
 
def page_favorites():
    favorites = load_favorites()
    if len(favorites) == 0:
        st.warning("You haven't saved any listings yet. Save one from the Find a Place page.")
        return
 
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
 
try:
    listings = load_listings()
    reviews = load_reviews()
    data_loaded = True
except FileNotFoundError:
    st.warning("Data files not found. Make sure the data folder is next to app.py.")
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
 