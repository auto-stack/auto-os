/* PLAN-127 guest init. Only manages processes, credentials and paths.
 * A successful exec is not evidence of a visible window. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/input.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>

#define RT "/tmp/os127-runtime"
#define ROOT "/opt/autoos"
#define TOOL ROOT "/libexec/autoos/tools-checked-av/bin/auto-ui-tool"
#define GNU "/opt/autoos-gnu"
/* One complete record, including its delimiter, on the shared UART. */
#define LOG(fmt, ...) printf("OS127_SESSION " fmt "\n", __VA_ARGS__)

static void check(int ok, const char *name) {
    if (!ok) { perror(name); exit(125); }
}
static void env(const char *key, const char *value) {
    check(setenv(key, value, 1)==0, key);
}
static int spawn(char **args) {
    pid_t pid=fork();
    check(pid>=0,"fork");
    if (!pid) {
        execv(args[0],args);
        perror(args[0]);
        _exit(127);
    }
    LOG("spawn pid=%d path=%s",pid,args[0]);
    return pid;
}
static int collect(pid_t pid, const char *role) {
    int status;
    pid_t child=waitpid(pid,&status,0);
    check(child>0,"waitpid");
    int rc=WIFEXITED(status)?WEXITSTATUS(status):128+WTERMSIG(status);
    LOG("wait role=%s pid=%d status=%d rc=%d",role,child,status,rc);
    return rc;
}
static void explicit_stop(int host, int client) {
    int k=open("/dev/input/event1",O_RDONLY|O_CLOEXEC|O_NONBLOCK);
    check(k>=0,"keyboard");
    for (;;) {
        int status;
        check(waitpid(client,&status,WNOHANG)==0 && waitpid(host,&status,WNOHANG)==0,
              "RQ session ended before F8");
        struct input_event ev[8];
        int n=read(k,ev,sizeof ev);
        if(n<0 && errno!=EAGAIN) check(0,"key-read");
        for(int j=0;j<n/(int)sizeof *ev;++j) {
            if (ev[j].type==EV_KEY && ev[j].code==KEY_F8 && ev[j].value==1) {
                LOG("stop host=%d sig=15",host);
                check(!kill(host,SIGTERM),"kill");
                close(k);
                return;
            }
        }
        usleep(150000);
    }
}
int main(int argc,char **argv) {
    setvbuf(stdout,NULL,_IONBF,0);
    if (argc!=2) return 64;
    int explicit=!strcmp(argv[1],"explicit");
    int rq=explicit||!strcmp(argv[1],"rq");
    if (!rq && strcmp(argv[1],"independent") && strcmp(argv[1],"display")) return 64;
    check(setgid(1000)==0 && setuid(1000)==0 && getuid()==1000 && geteuid()==1000,"identity");
    check(setuid(0)==-1 && errno==EPERM,"privilege regained");
    check(mkdir(RT,0700)==0 && mkdir("/tmp/home127",0700)==0,"mkdir");
    env("XDG_RUNTIME_DIR",RT);
    env("WAYLAND_DISPLAY","wayland-0");
    env("HOME","/tmp/home127");
    env("LD_LIBRARY_PATH",GNU "/lib");
    env("AUTO_OS_RQHOST_LAUNCHER",TOOL);
    env("FONTCONFIG_FILE",GNU "/fonts.conf");
    env("XKB_CONFIG_ROOT",GNU "/share/xkeyboard-config-2");
    env("XCOMPOSEFILE",GNU "/share/X11/locale/en_US.UTF-8/Compose");
    env("XDG_DATA_DIRS",GNU "/share:/usr/local/share:/usr/share");
    env("LOCPATH",GNU "/lib/locale");
    env("LANG","C.UTF-8");
    env("ICED_BACKEND","tiny-skia");
    /* Bound glibc arena reservations on this single-vCPU guest. */
    env("MALLOC_ARENA_MAX","1");
    LOG("mode=%s uid=%d pid=%d",argv[1],getuid(),getpid());
    int display=spawn((char *[]){"/bin/compositor",NULL});
    if (!strcmp(argv[1],"display")) return collect(display,"compositor");
    for (int i=0;access(RT "/wayland-0",F_OK);++i) {
        int st;
        check(waitpid(display,&st,WNOHANG)==0 && i<600,"display not ready");
        usleep(25000);
    }
    int host=-1;
    if(explicit) {
        host=spawn((char *[]){TOOL,"rqhost",NULL});
        for (int i=0;access(RT "/autoos-rq/autodesk-rqhost.sock",F_OK);i++) {
            int status;
            check(waitpid(host,&status,WNOHANG)==0 && i<400, "host not ready");
            usleep(25000);
        }
    }
    for(int round=1;round <= (explicit?1:2);++round) {
        char *args[]={"/bin/adopt-dyn",ROOT "/bin/ui-desktop","--launch-installed","counter",
            "--render-mode",rq?"rq":"independent","--packages-root",ROOT "/share/autoos/packages",
            "--release-manifest",ROOT "/share/autoos/releases/counter.release.json",NULL};
        LOG("round=%d mode=%s",round,argv[1]);
        int child=spawn(args+((rq&&!explicit)?0:1));
        if(explicit) {
            explicit_stop(host, child);
            check(collect(host,"explicit-host")==128+SIGTERM, "unexpected host status");
        }
        int rc=collect(child,(rq&&!explicit)?"supervisor":"launcher");
        if (rc) return rc;
        if (round==1 && !explicit) sleep(1);
    }
    LOG("finished mode=%s",argv[1]);
    check(!kill(display,SIGTERM),"stop display");
    return collect(display,"compositor")==128+SIGTERM ? 0 : 1;
}
