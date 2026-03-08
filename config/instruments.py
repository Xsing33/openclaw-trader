COMMODITY_ETFS = {
    "GLD": {
        "name": "SPDR Gold Shares",
        "commodity": "gold",
        "sector": "precious_metals",
    },
    "SLV": {
        "name": "iShares Silver Trust",
        "commodity": "silver",
        "sector": "precious_metals",
    },
    "COPX": {
        "name": "Global X Copper Miners ETF",
        "commodity": "copper",
        "sector": "industrial_metals",
    },
    "PALL": {
        "name": "Aberdeen Palladium ETF",
        "commodity": "palladium",
        "sector": "precious_metals",
    },
    "USO": {
        "name": "United States Oil Fund",
        "commodity": "crude_oil",
        "sector": "energy",
    },
    "UNG": {
        "name": "United States Natural Gas Fund",
        "commodity": "natural_gas",
        "sector": "energy",
    },
    "DBA": {
        "name": "Invesco DB Agriculture Fund",
        "commodity": "agriculture",
        "sector": "agriculture",
    },
    "PPLT": {
        "name": "Aberdeen Platinum ETF",
        "commodity": "platinum",
        "sector": "precious_metals",
    },
}

# Correlation groups — avoid over-concentrating in correlated assets
CORRELATION_GROUPS = {
    "precious_metals": ["GLD", "SLV", "PALL", "PPLT"],
    "energy": ["USO", "UNG"],
    "industrial_metals": ["COPX"],
    "agriculture": ["DBA"],
}
