"""Reference geography seeded on every environment (BRIEF §6)."""

CITIES: list[tuple[str, str]] = [
    ("Hyderabad", "Telangana"),
    ("Secunderabad", "Telangana"),
    ("Bengaluru", "Karnataka"),
    ("Chennai", "Tamil Nadu"),
    ("Mumbai", "Maharashtra"),
    ("Pune", "Maharashtra"),
    ("Delhi", "Delhi"),
    # Telugu states, for Launch Campaigns that target Telangana and Andhra Pradesh.
    ("Warangal", "Telangana"),
    ("Karimnagar", "Telangana"),
    ("Nizamabad", "Telangana"),
    ("Khammam", "Telangana"),
    ("Visakhapatnam", "Andhra Pradesh"),
    ("Vijayawada", "Andhra Pradesh"),
    ("Guntur", "Andhra Pradesh"),
    ("Tirupati", "Andhra Pradesh"),
    ("Nellore", "Andhra Pradesh"),
    ("Kakinada", "Andhra Pradesh"),
    ("Rajahmundry", "Andhra Pradesh"),
    ("Kurnool", "Andhra Pradesh"),
]

# Hyderabad areas with approximate centre coordinates (lat, lng).
HYDERABAD_LOCALITIES: list[tuple[str, float, float]] = [
    ("Chandanagar", 17.4937, 78.3290),
    ("Miyapur", 17.4968, 78.3548),
    ("Kukatpally", 17.4849, 78.4138),
    ("KPHB", 17.4930, 78.3990),
    ("Lingampally", 17.4876, 78.3177),
    ("BHEL", 17.5016, 78.3036),
    ("Madhapur", 17.4483, 78.3915),
    ("Gachibowli", 17.4401, 78.3489),
    ("Kondapur", 17.4699, 78.3578),
    ("Hitech City", 17.4435, 78.3772),
    ("Jubilee Hills", 17.4325, 78.4073),
    ("Banjara Hills", 17.4156, 78.4347),
    ("Ameerpet", 17.4375, 78.4483),
    ("Begumpet", 17.4447, 78.4664),
    ("Kompally", 17.5384, 78.4869),
    ("Dilsukhnagar", 17.3688, 78.5247),
    ("LB Nagar", 17.3457, 78.5522),
    ("Uppal", 17.4058, 78.5591),
    ("Secunderabad", 17.4399, 78.4983),
    ("Manikonda", 17.4045, 78.3870),
]
