"""MEDKEY internal codes; these are not official government identifiers."""
import re, unicodedata
STATES = {
 'Andhra Pradesh':'AP','Arunachal Pradesh':'AR','Assam':'AS','Bihar':'BR','Chhattisgarh':'CG','Goa':'GA','Gujarat':'GJ','Haryana':'HR','Himachal Pradesh':'HP','Jharkhand':'JH','Karnataka':'KA','Kerala':'KL','Madhya Pradesh':'MP','Maharashtra':'MH','Manipur':'MN','Meghalaya':'ML','Mizoram':'MZ','Nagaland':'NL','Odisha':'OD','Punjab':'PB','Rajasthan':'RJ','Sikkim':'SK','Tamil Nadu':'TN','Telangana':'TS','Tripura':'TR','Uttar Pradesh':'UP','Uttarakhand':'UK','West Bengal':'WB','Andaman and Nicobar Islands':'AN','Chandigarh':'CH','Dadra and Nagar Haveli and Daman and Diu':'DH','Delhi':'DL','Jammu and Kashmir':'JK','Ladakh':'LA','Lakshadweep':'LD','Puducherry':'PY'
}
DISTRICT_CODES={('TN','COIMBATORE'):'CBE',('TN','TIRUPPUR'):'TUP',('TN','TIRUPUR'):'TUP',('TN','CHENNAI'):'CHE',('KA','BENGALURU URBAN'):'BLR'}
def district_code(state, district):
 district=' '.join(district.strip().split())
 if not district or len(district)>50: raise ValueError('Enter a district name up to 50 characters')
 key=unicodedata.normalize('NFKD',district).encode('ascii','ignore').decode().upper()
 if not re.fullmatch(r'[A-Z0-9 .-]+',key): raise ValueError('Use letters, numbers, spaces or hyphens for district')
 code=DISTRICT_CODES.get((state,key), re.sub(r'[^A-Z0-9]+','-',key).strip('-'))
 if not code or len(code)>50: raise ValueError('Enter a valid district name')
 return code

def next_number(prefix, codes):
 pat=re.compile(r'^'+re.escape(prefix)+r'-(\d+)$')
 return max((int(m.group(1)) for code in codes if (m:=pat.fullmatch(code))),default=0)+1
