from fastapi import Depends, HTTPException, status
from auth import get_current_user

# ກວດສອບວ່າແມ່ນ Admin ບໍ່ (Level 1)
def role_admin_required(current_user = Depends(get_current_user)):
    if current_user.level != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, 
            detail="ສະເພາະ Admin ເທົ່ານັ້ນທີ່ຈັດການລະບົບໄດ້"
        )
    return current_user

# ກວດສອບວ່າແມ່ນ District ບໍ່ (Level 4)
def role_district_required(current_user = Depends(get_current_user)):
    if current_user.level != "district":
        raise HTTPException(status_code=403, detail="ສະເພາະເມືອງເທົ່ານັ້ນທີ່ມີສິດອັບໂຫລດ")
    return current_user