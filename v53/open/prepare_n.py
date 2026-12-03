"""Write text inputs for base.cpp and price.cpp. Local intermediate files only."""
import sys
import numpy as np
a=np.load(sys.argv[1])
b=np.load(sys.argv[2])
np.testing.assert_array_equal(a['ids'],b['ids'])
x=a['x'][:,:,1:]
rows=np.c_[a['aux'][:,8:],x.reshape(len(x),-1)]
np.savetxt(sys.argv[3],rows,fmt='%.16g')
np.savetxt(sys.argv[4],np.c_[rows,b['profile']],fmt='%.16g')
