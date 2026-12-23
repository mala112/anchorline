from .companion import main
if __name__=='__main__':
    import sys
    sys.stdout.reconfigure(encoding='utf-8')
    print(main(sys.argv[1:]))
