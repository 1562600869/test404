"""测试代码文件 - 包含各种技术债务样例"""
import os
import sys

# TODO: 需要重构这个模块
# FIXME: 内存泄漏问题
# HACK: 临时解决方案，需要优化
# XXX: 这段代码有问题

GLOBAL_CONFIG = {}
GLOBAL_CACHE = None


class LargeClass:
    """一个有很多方法的类"""

    def method1(self):
        pass

    def method2(self):
        pass

    def method3(self):
        pass

    def method4(self):
        pass

    def method5(self):
        pass

    def method6(self):
        pass

    def method7(self):
        pass

    def method8(self):
        pass

    def method9(self):
        pass

    def method10(self):
        pass

    def method11(self):
        pass

    def method12(self):
        pass

    def method13(self):
        pass

    def method14(self):
        pass

    def method15(self):
        pass

    def method16(self):
        pass

    def method17(self):
        pass

    def method18(self):
        pass

    def method19(self):
        pass

    def method20(self):
        pass

    def method21(self):
        pass


def too_many_params(a, b, c, d, e, f, g, h):
    """参数过多的函数"""
    return a + b + c + d + e + f + g + h


def very_long_function():
    """很长的函数"""
    x = 1
    x = x + 1
    x = x + 1
    x = x + 1
    x = x + 1
    x = x + 1
    x = x + 1
    x = x + 1
    x = x + 1
    x = x + 1
    x = x + 1
    x = x + 1
    x = x + 1
    x = x + 1
    x = x + 1
    x = x + 1
    x = x + 1
    x = x + 1
    x = x + 1
    x = x + 1
    x = x + 1
    x = x + 1
    x = x + 1
    x = x + 1
    x = x + 1
    x = x + 1
    x = x + 1
    x = x + 1
    x = x + 1
    x = x + 1
    x = x + 1
    x = x + 1
    x = x + 1
    x = x + 1
    x = x + 1
    x = x + 1
    x = x + 1
    x = x + 1
    x = x + 1
    x = x + 1
    x = x + 1
    x = x + 1
    x = x + 1
    x = x + 1
    x = x + 1
    x = x + 1
    x = x + 1
    x = x + 1
    x = x + 1
    x = x + 1
    x = x + 1
    x = x + 1
    x = x + 1
    x = x + 1
    return x


def high_complexity_function(a, b, c, d, e):
    """圈复杂度很高的函数"""
    result = 0
    if a > 0:
        if b > 0:
            if c > 0:
                if d > 0:
                    if e > 0:
                        result = 1
                    else:
                        result = 2
                else:
                    result = 3
            else:
                result = 4
        else:
            result = 5
    elif a < 0:
        if b < 0:
            if c < 0:
                result = 6
            else:
                result = 7
        else:
            result = 8
    else:
        result = 9

    for i in range(10):
        if i % 2 == 0:
            result += 1
        else:
            result -= 1

    while result < 100:
        result *= 2
        if result > 50:
            break

    try:
        if result > 10:
            raise ValueError("test")
    except ValueError:
        result = 0
    except TypeError:
        result = -1
    except Exception:
        result = -2

    return result


def duplicate_function_a(x, y, z):
    """重复函数A"""
    result = 0
    for i in range(x):
        for j in range(y):
            for k in range(z):
                result += i + j + k
    if result > 100:
        result = 100
    elif result < 0:
        result = 0
    return result


def duplicate_function_b(x, y, z):
    """重复函数B - 与A逻辑相同"""
    result = 0
    for i in range(x):
        for j in range(y):
            for k in range(z):
                result += i + j + k
    if result > 100:
        result = 100
    elif result < 0:
        result = 0
    return result


def set_global(value):
    """使用全局变量"""
    global GLOBAL_CACHE
    GLOBAL_CACHE = value
    GLOBAL_CONFIG['key'] = value
    return GLOBAL_CACHE
