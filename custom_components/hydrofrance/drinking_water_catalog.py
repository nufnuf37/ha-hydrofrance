"""SISE-Eaux parameter codes observed in official DIS files."""

PARAMETER_GROUPS = {
    "mineralization": ("TH", "TAC", "CA", "MG", "NA", "PH"),
    "disinfection": ("CL2LIB",),
    "nitrates": ("NO3",),
    "pesticides": ("471811R",),
    "pfas": ("PFOS", "PFOA", "SPFAS"),
    "metals": ("PB",),
    "microbiology": ("ECOLI",),
}
