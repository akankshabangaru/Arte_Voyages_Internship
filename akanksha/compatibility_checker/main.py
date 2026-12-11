
import csv
import os

# Find the project folder and dataset files
PROJECT_FOLDER = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "../..")
)

AIRPORTS_FILE = os.path.join(PROJECT_FOLDER, "datasets", "airports.dat")
ROUTES_FILE = os.path.join(PROJECT_FOLDER, "datasets", "routes.dat")


def load_airports():
    """Load airport details and create city and airport mappings."""

    city_airports = {}
    airport_details = {}

    with open(AIRPORTS_FILE, "r", encoding="utf-8") as file:
        reader = csv.reader(file)

        for row in reader:
            city = row[2].strip()
            country = row[3].strip()
            iata_code = row[4].strip()

            if city and country and iata_code and iata_code != "\\N":
                key = (city.lower(), country.lower())

                city_airports.setdefault(key, []).append(iata_code)

                airport_details[iata_code] = {
                    "city": city,
                    "country": country
                }

    return city_airports, airport_details


def load_routes():
    """Load available routes as airport-code pairs."""
    routes = set()

    with open(ROUTES_FILE, "r", encoding="utf-8") as file:
        reader = csv.reader(file)

        for row in reader:
            source = row[2].strip()
            destination = row[4].strip()

            if source and destination:
                routes.add((source, destination))

    return routes


def find_connecting_flights(source_airports, destination_airports, routes, airport_details):
    """Find possible one-stop connections between two cities."""

    for source in source_airports:

        for intermediate in airport_details:

            # Skip source and destination airports
            if intermediate in source_airports or intermediate in destination_airports:
                continue

            # Check source -> intermediate
            if (source, intermediate) not in routes:
                continue

            for destination in destination_airports:

                # Check intermediate -> destination
                if (intermediate, destination) in routes:
                    return intermediate

    return None

def check_itinerary(itinerary):
    airports, airport_details = load_airports()
    routes = load_routes()

    print("\nARTE VOYAGES")
    print("MULTI-COUNTRY ITINERARY COMPATIBILITY CHECKER")
    print("=" * 50)

    for stop in itinerary:
        print(f"{stop['city']}, {stop['country']} - {stop['days']} days")

    print("\nFLIGHT CONNECTIVITY REPORT")
    print("-" * 50)

    for index in range(len(itinerary) - 1):
        first = itinerary[index]
        second = itinerary[index + 1]

        first_key = (first["city"].lower(), first["country"].lower())
        second_key = (second["city"].lower(), second["country"].lower())

        source_airports = airports.get(first_key, [])
        destination_airports = airports.get(second_key, [])

        print(f"\n{first['city']} -> {second['city']}")

        if not source_airports or not destination_airports:
            print("Airport information not found in dataset.")
            continue

        direct_route_found = any(
            (source, destination) in routes
            for source in source_airports
            for destination in destination_airports
        )

        if direct_route_found:
            print("Direct route found in historical dataset.")

        else:
            print("No direct route found in historical dataset.")

            intermediate = find_connecting_flights(
                source_airports,
                destination_airports,
                routes,
                airport_details
            )

            if intermediate:
                details = airport_details.get(intermediate)

                if details:
                    print(
                        f"Possible one-stop connection via: "
                        f"{details['city']}, {details['country']} ({intermediate})"
                    )
                else:
                    print(f"Possible one-stop connection via airport: {intermediate}")

            else:
                print("No one-stop connection found in historical dataset.")
                print("Current schedules need verification.")


def main():
    itinerary = [
        {"city": "Delhi", "country": "India", "days": 2},
        {"city": "Kathmandu", "country": "Nepal", "days": 3},
        {"city": "Colombo", "country": "Sri Lanka", "days": 2}
    ]

    check_itinerary(itinerary)

if __name__ == "__main__":
    main()
